"""Popis destinace: kontinent a typ místa (🌊 moře, 🏞️ jezero, ⛰️ hory, 🏜️ poušť, 🏙️ město).

- Kontinent: ze souboru letišť v knihovně Ryanairu (sloupec continent) – funguje pro každé letiště.
- Typ místa: ruční seznam níže (hrubý odhad, ne přesná data). Letiště, které v seznamu není,
  typ nemá – stačí ho sem připsat: "XYZ": ["moře", "město"].
"""
import csv
from pathlib import Path

import ryanair

AIRPORTS_CSV = Path(ryanair.__file__).parent / "airports.csv"

CONTINENT_NAMES = {
    "EU": "Evropa", "AF": "Afrika", "AS": "Asie", "NA": "Sev. Amerika",
    "SA": "Jižní Amerika", "OC": "Oceánie", "AN": "Antarktida",
}

TAG_ICONS = {"moře": "🌊", "jezero": "🏞️", "hory": "⛰️", "poušť": "🏜️", "město": "🏙️"}

TAGS = {
    "ACE": ["moře"], "AGA": ["moře"], "AGP": ["moře", "město"], "ALC": ["moře"],
    "ALG": ["moře", "město"], "AMS": ["město"], "AOK": ["moře"], "ARN": ["moře", "město"],
    "ATH": ["moře", "město"], "AYT": ["moře"], "BCN": ["moře", "město"], "BDS": ["moře"],
    "BEG": ["město"], "BER": ["město"], "BEY": ["moře", "město"], "BFS": ["moře", "město"],
    "BGO": ["moře", "hory"], "BGW": ["poušť", "město"], "BGY": ["město"], "BHX": ["město"],
    "BIO": ["moře", "město"], "BLQ": ["město"], "BNX": ["hory"], "BOD": ["město"],
    "BOH": ["moře"], "BOJ": ["moře"], "BOS": ["moře", "město"], "BRI": ["moře"],
    "BRS": ["město"], "BSL": ["město"], "BTS": ["město"], "BUD": ["město"],
    "BVA": ["město"], "CAG": ["moře"], "CAI": ["poušť", "město"], "CDG": ["město"],
    "CFU": ["moře"], "CGN": ["město"], "CHQ": ["moře"], "CIA": ["město"],
    "CLJ": ["město"], "CPH": ["moře", "město"], "CRL": ["město"], "CTA": ["moře", "hory"],
    "DBV": ["moře"], "DJE": ["moře"], "DLM": ["moře"], "DTM": ["město"],
    "DUB": ["moře", "město"], "DUS": ["město"], "DXB": ["moře", "poušť", "město"], "EDI": ["moře", "město"],
    "EFL": ["moře"], "EIN": ["město"], "EMA": ["město"], "ESB": ["město"],
    "EVE": ["moře", "hory"], "EVN": ["hory", "město"], "FAO": ["moře"], "FCO": ["město"],
    "FLR": ["město"], "FNC": ["moře", "hory"], "FRA": ["město"], "FUE": ["moře"],
    "GDN": ["moře", "město"], "GLA": ["město"], "GOT": ["moře", "město"], "GRZ": ["město"],
    "GVA": ["jezero", "hory", "město"], "GYD": ["moře", "město"], "HAM": ["město"], "HEL": ["moře", "město"],
    "HRG": ["moře", "poušť"], "IBZ": ["moře"], "INI": ["město"], "INN": ["hory"],
    "IVL": ["hory"], "JSI": ["moře"], "KAO": ["hory"], "KEF": ["moře", "město"],
    "KGS": ["moře"], "KRK": ["město"], "KSC": ["město"], "KTT": ["hory"],
    "KUT": ["hory"], "KWI": ["moře", "poušť", "město"], "LBA": ["město"], "LCA": ["moře"],
    "LEI": ["moře", "poušť"], "LGW": ["město"], "LHR": ["město"], "LIL": ["město"],
    "LIN": ["město"], "LIS": ["moře", "město"], "LJU": ["hory", "město"], "LPA": ["moře"],
    "LPL": ["moře", "město"], "LTN": ["město"], "LYS": ["město"], "MAD": ["město"],
    "MAN": ["město"], "MLA": ["moře"], "MRS": ["moře", "město"], "MXP": ["město"],
    "NAP": ["moře", "město"], "NCL": ["moře", "město"], "NTE": ["město"], "OPO": ["moře", "město"],
    "ORY": ["město"], "OSL": ["moře", "město"], "OTP": ["město"], "PFO": ["moře"],
    "PMI": ["moře"], "PMO": ["moře", "město"], "PSA": ["moře"], "PSR": ["moře"],
    "RAK": ["poušť", "hory", "město"], "RBA": ["moře", "město"], "RIX": ["moře", "město"], "RMF": ["moře", "poušť"],
    "RMO": ["město"], "SAW": ["moře", "město"], "SEN": ["město"], "SJJ": ["hory", "město"],
    "SKG": ["moře", "město"], "SKP": ["hory", "město"], "SOF": ["hory", "město"], "SSH": ["moře", "poušť"],
    "STN": ["město"], "SUF": ["moře"], "SVQ": ["město"], "TFS": ["moře", "hory"],
    "TIA": ["město"], "TLV": ["moře", "město"], "TPS": ["moře"], "TRF": ["moře"],
    "TRN": ["hory", "město"], "TSF": ["moře", "město"], "TZL": ["město"], "VAR": ["moře"],
    "VLC": ["moře", "město"], "VNO": ["město"], "WAW": ["město"], "WMI": ["město"],
    "YUL": ["město"],
    # zatím mezi dealy nebyly, ale jsou u velkého jezera
    "FDH": ["jezero"], "SOB": ["jezero"], "OHD": ["jezero", "hory"], "KLU": ["jezero", "hory"],
    "ZRH": ["jezero", "město"],
}

_continents = None  # načte se při prvním použití (soubor má 60 000+ řádků)


def continent(airport):
    """'AGA' -> 'Afrika'. Neznámé letiště -> ''."""
    global _continents
    if _continents is None:
        _continents = {}
        with open(AIRPORTS_CSV, encoding="utf8", newline="") as f:
            for row in csv.DictReader(f):
                if row["iata_code"]:
                    _continents[row["iata_code"]] = CONTINENT_NAMES.get(row["continent"], "")
    return _continents.get(airport, "")


def tags(airport):
    """'HRG' -> '🌊 moře · 🏜️ poušť'. Neznámé letiště -> ''."""
    return " · ".join(f"{TAG_ICONS[t]} {t}" for t in TAGS.get(airport, []))


def by_water(airport):
    """True, když je destinace u moře nebo velkého jezera."""
    return "moře" in TAGS.get(airport, []) or "jezero" in TAGS.get(airport, [])
