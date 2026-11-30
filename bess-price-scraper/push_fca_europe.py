"""Publication d'un point « Prix FCA Europe €/kWh » dans l'onglet `bess_fca_europe`.

Source : export hebdo du Pricelist Generator (data/bess_fca_europe_<date>.json, prix de
vente catalogue agrégés — jamais de prix d'achat). Déclenché à la main via le workflow
`fca_europe_publish.yml` (l'humain valide chaque publication).

Upsert par date : une ligne existante à la même date est remplacée, sinon ajoutée.
Valeur vide = série absente ce jour-là (la page affiche « — »). Trois séries = moyennes par gamme SYN.
"""
import argparse
import json
import os
import re

from infolink_ess_scraper import SCOPES, SHEET_ID

TAB = "bess_fca_europe"
HEADER = ["date", "lc_dc_eur_kwh", "lc_ac_eur_kwh", "lu_ac_eur_kwh", "note"]
OLD_HEADER = ["date", "ci_eur_kwh", "utility_eur_kwh", "note"]   # avant le 30/11/2026 (C&I / Utility)
COMMENT = ("# date AAAA-MM-JJ · moyenne des prix de vente catalogue Synapsun (niveau A), HT, départ entrepôt Europe, "
           "hors transport, €/kWh, par gamme SYN-BAT-LC-DC / SYN-BAT-LC-AC / SYN-BAT-LU-AC — lignes '#' ignorées")


def valeur(txt: str):
    """'' ou 'null' → '' ; sinon nombre positif (virgule acceptée), refus sinon."""
    txt = (txt or "").strip().lower()
    if txt in ("", "null", "none"):
        return ""
    v = round(float(txt.replace(",", ".")), 1)
    if not 10 <= v <= 2000:
        raise ValueError(f"€/kWh hors plage plausible : {v}")
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--lcdc", default="")
    ap.add_argument("--lcac", default="")
    ap.add_argument("--luac", default="")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
        raise ValueError("date attendue AAAA-MM-JJ")
    vals = [valeur(a.lcdc), valeur(a.lcac), valeur(a.luac)]
    if all(v == "" for v in vals):
        raise ValueError("aucune valeur : rien à publier")
    row = [a.date, *vals, a.note.strip()[:500]]

    import gspread
    from google.oauth2.service_account import Credentials
    creds = Credentials.from_service_account_info(json.loads(os.environ["GOOGLE_CREDENTIALS_JSON"]), scopes=SCOPES)
    ws = gspread.authorize(creds).open_by_key(SHEET_ID).worksheet(TAB)
    head = [h.strip().lower() for h in ws.row_values(1)]
    if head[:4] == OLD_HEADER and not [d for d in ws.col_values(1)[1:] if d and not d.startswith("#")]:
        ws.update(values=[HEADER, [COMMENT, "", "", "", ""]], range_name="A1:E2", value_input_option="RAW")
        print(f"{TAB} : en-tête migré vers 3 gammes SYN")
    elif head[:5] != HEADER:
        raise RuntimeError(f"en-tête inattendu dans {TAB} : {head}")
    dates = ws.col_values(1)
    if a.date in dates:
        n = dates.index(a.date) + 1
        ws.update(values=[row], range_name=f"A{n}:E{n}", value_input_option="RAW")
        print(f"{TAB} : ligne {n} remplacée → {row}")
    else:
        ws.append_row(row, value_input_option="RAW")
        print(f"{TAB} : ligne ajoutée → {row}")


if __name__ == "__main__":
    main()
