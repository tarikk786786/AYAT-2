"""Original AYAT command-center color presets (no Qt or network dependencies)."""
from __future__ import annotations

OBSIDIAN = "#ed4945"
ATLAS = "#43cadc"
SAND = "#d6c3a5"

# Each role has a distinct color to permit simultaneous stylesheet retheming.
SAND_PALETTE = dict(BG="#141719", PANEL="#202527", PANEL2="#292f31",
    BORDER="#3c4648", BORDER_B="#637174", BORDER_A="#485457",
    PRI=SAND, PRI_DIM="#b8a789", PRI_GHO="#403a30",
    TEXT="#e2e8e7", TEXT_DIM="#b4c0c0", TEXT_MED="#d0d8d7",
    WHITE="#f5f2ec", DARK="#171d1e", BAR_BG="#202526")

PRESETS = {
    OBSIDIAN: dict(BG="#060708", PANEL="#101113", PANEL2="#17181b",
        BORDER="#292b30", BORDER_B="#55585e", BORDER_A="#3c3f45",
        PRI=OBSIDIAN, PRI_DIM="#e18e8a", PRI_GHO="#481e21",
        TEXT="#e9eaec", TEXT_DIM="#aeb1b8", TEXT_MED="#cbd0d4",
        WHITE="#fafbfc", DARK="#0b0c0e", BAR_BG="#131416"),
    ATLAS: dict(BG="#02090c", PANEL="#081218", PANEL2="#0c1b22",
        BORDER="#203740", BORDER_B="#3d6470", BORDER_A="#294953",
        PRI=ATLAS, PRI_DIM="#81c3ce", PRI_GHO="#103640",
        TEXT="#e0eef1", TEXT_DIM="#a5c0c6", TEXT_MED="#c4dadd",
        WHITE="#f4fafb", DARK="#050e13", BAR_BG="#10191d"),
    SAND: SAND_PALETTE,
}


def globe_style(accent: str) -> str:
    return {OBSIDIAN: "silver", ATLAS: "cyan"}.get(accent, "natural")
