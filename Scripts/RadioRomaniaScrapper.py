from playwright.sync_api import sync_playwright
import pandas as pd
import streamlit as st
import time
from urllib.parse import urljoin, urlparse


def _get_search_pages(page, search_link):
    search_path = urlparse(search_link).path.rstrip("/")
    links = {search_link}

    for anchor in page.locator("a").all():
        href = anchor.get_attribute("href")
        if not href:
            continue

        link = urljoin(search_link, href)
        path = urlparse(link).path.rstrip("/")
        if path == search_path or path.startswith(f"{search_path}/page/"):
            links.add(link)

    return links


def scrape_article(search_link, file_name):
    with sync_playwright() as pw:

        browser = pw.chromium.launch(headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.goto(search_link, wait_until="domcontentloaded")

        cookie_btn = page.locator("#onetrust-accept-btn-handler")
        if cookie_btn.count() > 0 and cookie_btn.is_visible():
            cookie_btn.click()
            print("Am acceptat cookie-urile.")

        extracted_data = []
        search_pages = [search_link]
        page_number = 0

        while page_number < len(search_pages):
            page_link = search_pages[page_number]
            page.goto(page_link, wait_until="domcontentloaded")
            page.wait_for_selector("div.widget-news.widget-news--B", timeout=10_000)
            print(f"Procesez pagina {page_number + 1}: {page_link}")

            for discovered_link in _get_search_pages(page, page_link):
                if discovered_link not in search_pages:
                    search_pages.append(discovered_link)

            rows = page.locator("div.widget-news.widget-news--B").all()
            for row in rows:
                for article in row.locator("div.news-item").all():
                    thumbnail_loc = article.locator("div.thumb>img.wow.fadeIn")
                    date_loc = article.locator("span.news-item__date")
                    title_loc = article.locator("div.news-item__title h2")
                    desc_loc = article.locator("p.news-item__intro")
                    link_loc = article.locator("a.link")
                    article_link = link_loc.get_attribute("href") if link_loc.count() > 0 else None

                    if article_link:
                        article_link = urljoin(page_link, article_link)
                    if article_link and not any(item["link"] == article_link for item in extracted_data):
                        extracted_data.append({
                            "data_publicare": date_loc.inner_text().strip() if date_loc.count() > 0 else "Fără dată",
                            "titlu": title_loc.inner_text().strip() if title_loc.count() > 0 else "Fără titlu",
                            "descriere": desc_loc.inner_text().strip() if desc_loc.count() > 0 else "Fără descriere",
                            "link": article_link,
                            "thumbnail": thumbnail_loc.get_attribute("src") if thumbnail_loc.count() > 0 else "Fără thumbnail"
                        })
            page_number += 1

        print(f"Pagini de căutare procesate: {len(search_pages)}")

        for index, item in enumerate(extracted_data, start=1):
            time.sleep(2)
            page.goto(item["link"], wait_until="domcontentloaded")
            print(f"Procesez articolul {index}/{len(extracted_data)}")

            try:
                page.wait_for_selector("article.articol", timeout=5_000)

                strong_elements = page.locator("article.articol p:not(.articol__autor-data) strong").all_inner_texts()
                full_description = " ".join(text.strip() for text in strong_elements if text.strip())
                paragraphs = page.locator("article.articol p").all_inner_texts()
                article_content = full_description + "\n" + "\n".join(p.strip() for p in paragraphs if p.strip())
                item["full_description"] = full_description
                item["continut"] = article_content

            except Exception as e:
                print(f"Eroare la extragerea conținutului pentru {item['link']}: {e}")
                item["continut"] = "Eroare sau fără conținut"

        if extracted_data:
            df = pd.DataFrame(extracted_data)
            df.to_csv(file_name, index=False, encoding="utf-8")
            print(f"\nDatele au fost salvate cu succes în '{file_name}'!")
        else:
            print("\nNu am găsit date pentru a salva.")

        browser.close()


def see_data(file_name):
    st.set_page_config(page_title="Articole Radio Constanța", layout="wide")
    st.title("🔥 Monitorizare Incendii de Vegetație")

    df = pd.read_csv(file_name)
    st.metric(label="Total articole extrase", value=len(df))

    # Afișare tabelară interactivă (poți sorta și căuta în ea)
    st.subheader("Baza de date generală")
    st.dataframe(df[["data_publicare", "titlu", "link"]], use_container_width=True)

    # Afișare detaliată pentru citirea conținutului
    st.subheader("Citește articolele")
    for index, row in df.iterrows():
        # Creăm o casetă extensibilă pentru fiecare articol
        with st.expander(f"{row['data_publicare']} | {row['titlu']}"):
            st.markdown(f"**Descriere:** {row['descriere']}")
            st.markdown(f"[🔗 Deschide pe site-ul original]({row['link']})")
            st.image(row["thumbnail"], use_container_width=True)
            st.divider()
            st.write(row['continut'])

def concat_data(main_file_name, extra_file_name):
    df1 = pd.read_csv(main_file_name)
    df2 = pd.read_csv(extra_file_name)
    df_concat = pd.concat([df1, df2], ignore_index=True)
    df_concat.to_csv(main_file_name, index=False, encoding="utf-8")



if __name__ == "__main__":
    SEARCH_LINK = "https://www.radiobrasovfm.ro/cautare/?key=incendiu+vegetatie"
    OUTPUT_FILE_NAME = "RadioBrasov_incendii.csv"

    scrape_article(SEARCH_LINK, OUTPUT_FILE_NAME)