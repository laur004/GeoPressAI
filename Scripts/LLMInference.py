import pandas as pd
import json
import os
import time
from groq import Groq as GroqClient
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_MAX_RETRIES = int(os.getenv("GROQ_MAX_RETRIES", "4"))
GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "120"))

if not GROQ_API_KEY:
    raise RuntimeError(
        "Lipsește GROQ_API_KEY. Creează un fișier .env sau setează variabila de mediu."
    )

client = GroqClient(api_key=GROQ_API_KEY, timeout=GROQ_TIMEOUT_SECONDS)

ENTITY_SCHEMA = {
    "type": "object",
    "properties": {
        "locatia": {
            "type": "object",
            "properties": {
                "judet": {"type": ["string", "null"]},
                "localitate": {"type": ["string", "null"]},
                "locatie_specifica": {"type": ["string", "null"]},
            },
            "required": ["judet", "localitate", "locatie_specifica"],
            "additionalProperties": False,
        },
        "momentul_producerii": {
            "type": "object",
            "properties": {
                "data": {"type": ["string", "null"]},
                "ora": {"type": ["string", "null"]},
                "descriere_momentul_producerii": {"type": ["string", "null"]},
            },
            "required": ["data", "ora", "descriere_momentul_producerii"],
            "additionalProperties": False,
        },
        "suprafata_afectata": {"type": ["string", "null"]},
        "pagube": {"type": ["string", "null"]},
        "cauzele": {"type": ["string", "null"]},
    },
    "required": [
        "locatia",
        "momentul_producerii",
        "suprafata_afectata",
        "pagube",
        "cauzele",
    ],
    "additionalProperties": False,
}

def extract_entities(text_articol, data_publicare):
    prompt = f"""
    Analizează următorul articol de știri din România despre un dezastru natural/incident.
    Returnează STRICT un obiect JSON valid, fără niciun alt text explicativ, respectând această structură:

    {{
        "locatia": {{
            "judet": "Numele județului (ex. Prahova). Dacă nu e menționat direct, dar se deduce din localitate, adaugă-l.",
            "localitate": "Numele orașului, comunei sau satului afectat.",
            "locatie_specifica": "Orice detaliu suplimentar exact: strada, cartierul, intersecția, versantul sau repere clare (ex. 'strada Principală', 'DJ 105 km 4'). Dacă nu există în text, returnează null."
        }},
        "momentul_producerii": {{
            "data": "Data producerii evenimentului în format YYYY-MM-DD. Dacă nu poate fi determinată, returnează null.",
            "ora": "Ora producerii evenimentului în format HH:MM, folosind formatul de 24 de ore. Dacă articolul menționează doar ora și minutele, completează secundele cu 00. Dacă ora nu poate fi determinată, returnează null.",
            "descriere_momentul_producerii": "Formularea din articol referitoare la momentul producerii evenimentului (ex. 'marți seara', 'în jurul orei 14:30'). Dacă nu există, returnează null."
        }},
        "suprafata_afectata": "Dimensiunea zonei afectate (ex. '50 hectare', '2000 mp'). Dacă nu e menționat, returnează null.",
        "pagube": "Victime umane, animale afectate, locuințe, utilaje sau alte bunuri materiale distruse. Dacă nu e menționat, returnează null.",
        "cauzele": "Motivul declanșării incidentului. Dacă nu e menționat, returnează null."
        
    }}

    Reguli pentru determinarea momentului producerii:

        - Nu confunda data publicării articolului cu data producerii evenimentului.
        - Folosește data publicării articolului ca reper pentru expresii relative precum 'astăzi', 'ieri' sau 'marți'.
        - Nu inventa o oră dacă aceasta nu este menționată sau nu poate fi dedusă în mod justificat.
        - Dacă data sau ora sunt aproximative, păstrează această informație în descriere_originala.
        - Toate datele și orele trebuie interpretate în fusul orar local al României. Nu adăuga un decalaj UTC dacă acesta nu poate fi stabilit corect.

    Regulă critică: Ignoră orașul de unde scrie jurnalistul sau unde este sediul autorităților și concentrează-te strict pe locul producerii evenimentului.

    Data publicarii: {data_publicare}
    Articol: {text_articol}
    """
    
    for attempt in range(1, GROQ_MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "disaster_event_entities",
                        "strict": True,
                        "schema": ENTITY_SCHEMA,
                    },
                },
            )
            break
        except Exception as error:
            error_text = str(error)
            is_temporary = (
                "503" in error_text
                or "UNAVAILABLE" in error_text
                or "timed out" in error_text.lower()
                or "timeout" in error_text.lower()
            )
            is_quota_exhausted = (
                "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error)
            )
            if is_quota_exhausted:
                raise RuntimeError(
                    "Cota sau limita Groq a fost epuizată. "
                    "Progresul procesat până acum a fost salvat. "
                    "Rulează din nou mai târziu sau verifică limitele din Groq Console."
                ) from error

            if not is_temporary or attempt == GROQ_MAX_RETRIES:
                raise RuntimeError(
                    f"Apelul Groq a eșuat pentru modelul '{GROQ_MODEL}': {error}. "
                    "Verifică cheia API, conexiunea, modelul și cotele din Groq Console."
                ) from error

            delay = 5 * 2 ** (attempt - 1)
            print(
                f"Groq este temporar indisponibil (încercarea {attempt}/"
                f"{GROQ_MAX_RETRIES}). Reîncerc în {delay}s...",
                flush=True,
            )
            time.sleep(delay)

    return json.loads(response.choices[0].message.content or "{}")





def add_entities_to_dataset(in_file_name, out_file_name):
    df = pd.read_csv(in_file_name)
    total = len(df)
    started_at = time.perf_counter()
    rezultate = []
    completed_by_link = {}
    output_fields = list(df.columns) + [
        "judet",
        "localitate",
        "locatie_specifica",
        "data",
        "ora",
        "descriere_momentul_producerii",
        "suprafata_afectata",
        "pagube",
        "cauzele",
        "ai_extraction_status",
    ]

    if os.path.exists(out_file_name) and os.path.getsize(out_file_name) > 0:
        try:
            checkpoint_df = pd.read_csv(out_file_name, dtype=str).fillna("")
        except pd.errors.EmptyDataError:
            checkpoint_df = pd.DataFrame()

        if "link" in checkpoint_df.columns and "ai_extraction_status" in checkpoint_df.columns:
            completed_by_link = {
                row["link"]: {
                    field: row.get(field, "")
                    for field in output_fields
                }
                for _, row in checkpoint_df.iterrows()
                if row["link"] and row["ai_extraction_status"] == "completed"
            }
            print(
                f"Checkpoint găsit: {len(completed_by_link)}/{total} articole finalizate.",
                flush=True,
            )
        else:
            print(
                "Fișierul de ieșire nu este un checkpoint valid; încep un output nou.",
                flush=True,
            )
    elif os.path.exists(out_file_name):
        print(
            "Fișierul de ieșire este gol; încep un output nou.",
            flush=True,
        )

    for article_number, (row_index, row) in enumerate(df.iterrows(), start=1):
        print(f"Procesez articolul {article_number}/{total}...", flush=True)
        article_started_at = time.perf_counter()
        link = str(row.get("link", ""))

        if link in completed_by_link:
            rezultate.append(completed_by_link[link])
            print(f"Sar peste articolul {article_number}; există deja în checkpoint.", flush=True)
            continue

        text_articol = str(row.get("continut", ""))
        data_publicare = row.get("data_publicare")

        try:
            date_extrase = extract_entities(text_articol, data_publicare)
        except Exception as error:
            raise RuntimeError(
                f"Eroare la articolul {row_index} ({row.get('link', 'fără link')}): {error}"
            ) from error

        row_modificat = row.to_dict()
        loc = date_extrase.get("locatia") or {}

        row_modificat["judet"] = loc.get("judet")
        row_modificat["localitate"] = loc.get("localitate")
        row_modificat["locatie_specifica"] = loc.get("locatie_specifica")
        
        momentul_producerii = date_extrase.get("momentul_producerii") or {}
        
        row_modificat["data"] = momentul_producerii.get("data")
        row_modificat["ora"] = momentul_producerii.get("ora")
        row_modificat["descriere_momentul_producerii"] = momentul_producerii.get("descriere_momentul_producerii")

        row_modificat["suprafata_afectata"] = date_extrase.get("suprafata_afectata")
        row_modificat["pagube"] = date_extrase.get("pagube")
        row_modificat["cauzele"] = date_extrase.get("cauzele")
        row_modificat["ai_extraction_status"] = "completed"
        
        rezultate.append(row_modificat)
        pd.DataFrame(rezultate, columns=output_fields).to_csv(
            out_file_name, index=False, encoding="utf-8"
        )
        elapsed = time.perf_counter() - started_at
        article_elapsed = time.perf_counter() - article_started_at
        average = elapsed / article_number
        remaining = max(total - article_number, 0)
        eta_seconds = round(average * remaining)
        print(
            f"Finalizat {article_number}/{total} în {article_elapsed:.1f}s; "
            f"ETA aproximativă: {eta_seconds // 60}m {eta_seconds % 60}s",
            flush=True,
        )

    # Salvăm datele îmbogățite într-un nou fișier
    df_final = pd.DataFrame(rezultate, columns=output_fields)
    df_final.to_csv(out_file_name, index=False, encoding="utf-8")
    print(f"\nProcesare completă! Datele au fost salvate în '{out_file_name}'.")






def visualize_dataset_with_entities(file_name):
    
    st.set_page_config(page_title="Articole Radio Constanța", layout="wide")
    st.title("🔥 Monitorizare Incendii de Vegetație")

    df = pd.read_csv(file_name)
    st.metric(label="Total articole extrase", value=len(df))

    # Afișare tabelară interactivă (poți sorta și căuta în ea)
    st.subheader("Baza de date generală")
    st.dataframe(df[["data_publicare", "titlu", "link"]], width='stretch')

    # Afișare detaliată pentru citirea conținutului
    st.subheader("Citește articolele")
    for index, row in df.iterrows():
        # Creăm o casetă extensibilă pentru fiecare articol
        with st.expander(f"{row['data_publicare']} | {row['titlu']}"):
            st.markdown(f"**Descriere:** {row['descriere']}")
            st.markdown(f"[🔗 Deschide pe site-ul original]({row['link']})")
            st.image(row["thumbnail"], width='stretch')
            st.divider()
            st.write(row['continut'])

            st.divider()
            st.markdown(f"**Judet:** {row['judet']}")
            st.markdown(f"**Localitate:** {row['localitate']}")
            st.markdown(f"**Locatie specifica:** {row['locatie_specifica']}")

            st.markdown(f"**Data producerii:** {row['data']}")
            st.markdown(f"**Ora producerii:** {row['data']}")
            st.markdown(f"**Descriere momentul producerii:** {row['descriere_momentul_producerii']}")

            st.markdown(f"**Suprafata afectata:** {row['suprafata_afectata']}")
            st.markdown(f"**Pagube:** {row['pagube']}")
            st.markdown(f"**Cauzele:** {row['cauzele']}")
            
def concat_data(main_file_name, extra_file_name):
    df1 = pd.read_csv(main_file_name)
    df2 = pd.read_csv(extra_file_name)
    df_concat = pd.concat([df1, df2], ignore_index=True)
    df_concat.to_csv(main_file_name, index=False, encoding="utf-8")

if __name__ == "__main__":
    datasets = [
        ("RadioBucuresti_incendii.csv", "RadioBucuresti_incendii_AI_enrichment.csv"),
        ("RadioBrasov_incendii.csv", "RadioBrasov_incendii_AI_enrichment.csv"),
    ]

    for in_file_name, out_file_name in datasets:
        add_entities_to_dataset(in_file_name, out_file_name)