from __future__ import annotations

import os

_BASE = {
    "BG": "#070A13",
    "PANEL": "#0B1120",
    "PANEL_ALT": "#10182B",
    "BORDER": "#16233B",
    "BORDER_HI": "#24375A",
    "TEXT": "#F1F5F9",
    "TEXT_DIM": "#8292AA",
    "ACCENT": "#1E6BFF",
    "ACCENT_HOVER": "#3B82F6",
    "ACCENT_TINT": "#0D2247",
    "ACCENT_PRESSED": "#0052CC",
    "ON_ACCENT": "#FFFFFF",
    "DANGER": "#EF4444",
    "OK": "#00E599",
    "WARN": "#F59E0B",
    "SIDEBAR_TOP": "#080D1A",
    "SIDEBAR_BOTTOM": "#050812",
    "HOVER": "#131E33",
    "DANGER_BG": "#2E151B",
    "DANGER_BORDER": "#5C222D",
    "DANGER_BG_HOVER": "#3D1A23",
    "OK_BG": "#0B261C",
    "WARN_BG": "#2B2110",
    "HERO_TOP": "#0E1C38",
    "BRAND_A": "#1E6BFF",
    "BRAND_B": "#00D2FF",
    "GLOW_A": "#0066FF",
    "GLOW_B": "#9B51E0",
    "GLOW_ALPHA_A": 45,
    "GLOW_ALPHA_B": 30,
    "C1": "#00D2FF",
    "C2": "#2F80ED",
    "C3": "#A855F7",
    "C4": "#0080FF",
}

PALETTES: dict[str, dict] = {
    "GRAPHITE": {
        **_BASE,
        "BG": "#0B0D10", "PANEL": "#12151A", "PANEL_ALT": "#1A1E25", "BORDER": "#242932", "BORDER_HI": "#363D4A",
        "TEXT": "#ECEFF4", "TEXT_DIM": "#88919E", "ACCENT": "#4D9BFF", "ACCENT_HOVER": "#70B2FF",
        "ACCENT_TINT": "#15283F", "ACCENT_PRESSED": "#2F7FE0", "ON_ACCENT": "#F2F7FF",
        "DANGER": "#E5484D", "OK": "#46C68B", "WARN": "#E8A33D",
        "SIDEBAR_TOP": "#0F1116", "SIDEBAR_BOTTOM": "#0A0C0F", "HOVER": "#1C2029",
        "DANGER_BG": "#331A1C", "DANGER_BORDER": "#69383B", "DANGER_BG_HOVER": "#422224",
        "OK_BG": "#12301F", "WARN_BG": "#332A14", "HERO_TOP": "#131E2E",
        "BRAND_A": "#4D9BFF", "BRAND_B": "#7C86FF", "GLOW_A": "#4D9BFF", "GLOW_B": "#7C86FF",
        "GLOW_ALPHA_A": 40, "GLOW_ALPHA_B": 26,
        "C1": "#4FA3F7", "C2": "#8892FF", "C3": "#46C68B", "C4": "#E8A33D",
    },
    "TRUE_BLACK": {
        **_BASE,
        "BG": "#000000", "PANEL": "#08080A", "PANEL_ALT": "#0E0E11", "BORDER": "#1A1A1E", "BORDER_HI": "#2A2A30",
        "TEXT": "#F5F5F5", "TEXT_DIM": "#8A8A92", "ACCENT": "#E0E0E3", "ACCENT_HOVER": "#FFFFFF",
        "ACCENT_TINT": "#18181C", "ACCENT_PRESSED": "#B8B8BD", "ON_ACCENT": "#08080A",
        "DANGER": "#E5484D", "OK": "#3ECF8E", "WARN": "#E0A03C",
        "SIDEBAR_TOP": "#040405", "SIDEBAR_BOTTOM": "#000000", "HOVER": "#121214",
        "DANGER_BG": "#2E1416", "DANGER_BORDER": "#6B3438", "DANGER_BG_HOVER": "#3D1B1E",
        "OK_BG": "#0F2B1E", "WARN_BG": "#2E2510", "HERO_TOP": "#151519",
        "BRAND_A": "#E8E8EA", "BRAND_B": "#B9B9C0", "GLOW_A": "#8A8A92", "GLOW_B": "#5A5A62",
        "GLOW_ALPHA_A": 36, "GLOW_ALPHA_B": 24,
        "C1": "#D8D8DB", "C2": "#A8A8B0", "C3": "#3ECF8E", "C4": "#E0A03C",
    },
    "TITANIUM": {
        **_BASE,
        "BG": "#03050B", "PANEL": "#080C16", "PANEL_ALT": "#0F1422", "BORDER": "#1A2438", "BORDER_HI": "#2E4066",
        "TEXT": "#F8FAFC", "TEXT_DIM": "#94A3B8", "ACCENT": "#00E5FF", "ACCENT_HOVER": "#38F3FF",
        "ACCENT_TINT": "#0A2533", "ACCENT_PRESSED": "#00B8D4", "ON_ACCENT": "#001018",
        "DANGER": "#FF5C7A", "OK": "#00FFA3", "WARN": "#FFB84D",
        "SIDEBAR_TOP": "#050812", "SIDEBAR_BOTTOM": "#02030A", "HOVER": "#131C30",
        "DANGER_BG": "#2A1218", "DANGER_BORDER": "#6B2A36", "DANGER_BG_HOVER": "#3A1820",
        "OK_BG": "#0A261A", "WARN_BG": "#2E2410", "HERO_TOP": "#0A1830",
        "BRAND_A": "#00E5FF", "BRAND_B": "#8B5CF6", "GLOW_A": "#00E5FF", "GLOW_B": "#8B5CF6",
        "GLOW_ALPHA_A": 50, "GLOW_ALPHA_B": 35,
        "C1": "#00E5FF", "C2": "#8B5CF6", "C3": "#FF5C9D", "C4": "#00FFA3",
    },
    "FOREST": {
        **_BASE,
        "BG": "#0E1410", "PANEL": "#151D17", "PANEL_ALT": "#1C261E", "BORDER": "#2A3A2E", "BORDER_HI": "#3C5442",
        "TEXT": "#E7F0E9", "TEXT_DIM": "#8CA08F", "ACCENT": "#74B98E", "ACCENT_HOVER": "#8FD0A5",
        "ACCENT_TINT": "#163024", "ACCENT_PRESSED": "#53976F", "ON_ACCENT": "#0C1A10",
        "DANGER": "#D9585E", "OK": "#78C98F", "WARN": "#C9A75B",
        "SIDEBAR_TOP": "#121A14", "SIDEBAR_BOTTOM": "#0C120E", "HOVER": "#1F2B22",
        "DANGER_BG": "#331A1D", "DANGER_BORDER": "#6B3A40", "DANGER_BG_HOVER": "#422327",
        "OK_BG": "#123021", "WARN_BG": "#322A16", "HERO_TOP": "#1A2A1E",
        "BRAND_A": "#74B98E", "BRAND_B": "#4D9E7E", "GLOW_A": "#74B98E", "GLOW_B": "#4D9E7E",
        "GLOW_ALPHA_A": 40, "GLOW_ALPHA_B": 26,
        "C1": "#74B98E", "C2": "#4D9E7E", "C3": "#C9A75B", "C4": "#67A8C4",
    },
    "BURGUNDY": {
        **_BASE,
        "BG": "#171012", "PANEL": "#201619", "PANEL_ALT": "#2A1C20", "BORDER": "#3E2830", "BORDER_HI": "#573844",
        "TEXT": "#F2E8EA", "TEXT_DIM": "#A18B90", "ACCENT": "#C25B74", "ACCENT_HOVER": "#DB7A90",
        "ACCENT_TINT": "#3A1F27", "ACCENT_PRESSED": "#A1435C", "ON_ACCENT": "#FFFFFF",
        "DANGER": "#E05F6B", "OK": "#6FB788", "WARN": "#C9A05B",
        "SIDEBAR_TOP": "#1B1215", "SIDEBAR_BOTTOM": "#141012", "HOVER": "#2D1F24",
        "DANGER_BG": "#3A1D22", "DANGER_BORDER": "#7A4048", "DANGER_BG_HOVER": "#4A252C",
        "OK_BG": "#14301F", "WARN_BG": "#332A14", "HERO_TOP": "#2C1A20",
        "BRAND_A": "#C25B74", "BRAND_B": "#B05C86", "GLOW_A": "#C25B74", "GLOW_B": "#8A4E66",
        "GLOW_ALPHA_A": 40, "GLOW_ALPHA_B": 26,
        "C1": "#C25B74", "C2": "#B05C86", "C3": "#6FB788", "C4": "#C9A05B",
    },
    "MIDNIGHT": {
        **_BASE,
        "BG": "#0D111E", "PANEL": "#141A2C", "PANEL_ALT": "#1C2438", "BORDER": "#2C3750", "BORDER_HI": "#415070",
        "TEXT": "#E9EEF9", "TEXT_DIM": "#8A95AF", "ACCENT": "#5A77D6", "ACCENT_HOVER": "#7B94E6",
        "ACCENT_TINT": "#1C2850", "ACCENT_PRESSED": "#405CC0", "ON_ACCENT": "#0D1326",
        "DANGER": "#DD5A66", "OK": "#55BE8B", "WARN": "#D6A45C",
        "SIDEBAR_TOP": "#131A2B", "SIDEBAR_BOTTOM": "#0B0F1A", "HOVER": "#1F2941",
        "DANGER_BG": "#341A1F", "DANGER_BORDER": "#6D3A44", "DANGER_BG_HOVER": "#432228",
        "OK_BG": "#123021", "WARN_BG": "#332A16", "HERO_TOP": "#1A2442",
        "BRAND_A": "#5A77D6", "BRAND_B": "#8A6BD8", "GLOW_A": "#5A77D6", "GLOW_B": "#7B5FD0",
        "GLOW_ALPHA_A": 42, "GLOW_ALPHA_B": 28,
        "C1": "#5A77D6", "C2": "#7B5FD0", "C3": "#4FC3E0", "C4": "#D6A45C",
    },
    "AUBERGINE": {
        **_BASE,
        "BG": "#14101E", "PANEL": "#1B162A", "PANEL_ALT": "#241E36", "BORDER": "#362B4A", "BORDER_HI": "#4C3C66",
        "TEXT": "#EFE9FA", "TEXT_DIM": "#9A8CB8", "ACCENT": "#A18BE0", "ACCENT_HOVER": "#BBA6F0",
        "ACCENT_TINT": "#2C2250", "ACCENT_PRESSED": "#7F66C8", "ON_ACCENT": "#14102A",
        "DANGER": "#DE5A70", "OK": "#5FC08E", "WARN": "#CFA85C",
        "SIDEBAR_TOP": "#181327", "SIDEBAR_BOTTOM": "#11101A", "HOVER": "#282042",
        "DANGER_BG": "#361B26", "DANGER_BORDER": "#6D3A46", "DANGER_BG_HOVER": "#45222F",
        "OK_BG": "#133021", "WARN_BG": "#332A16", "HERO_TOP": "#241A3E",
        "BRAND_A": "#A18BE0", "BRAND_B": "#B06BD6", "GLOW_A": "#A18BE0", "GLOW_B": "#B06BD6",
        "GLOW_ALPHA_A": 40, "GLOW_ALPHA_B": 26,
        "C1": "#A18BE0", "C2": "#B06BD6", "C3": "#5FC08E", "C4": "#CFA85C",
    },
    "ESPRESSO": {
        **_BASE,
        "BG": "#16120F", "PANEL": "#1F1916", "PANEL_ALT": "#29211C", "BORDER": "#3D3229", "BORDER_HI": "#584838",
        "TEXT": "#F0E8DD", "TEXT_DIM": "#A7947D", "ACCENT": "#C99860", "ACCENT_HOVER": "#DEB27A",
        "ACCENT_TINT": "#3A2B1C", "ACCENT_PRESSED": "#A87A44", "ON_ACCENT": "#1B130B",
        "DANGER": "#D8625E", "OK": "#9EBB6E", "WARN": "#D8B05C",
        "SIDEBAR_TOP": "#1A1411", "SIDEBAR_BOTTOM": "#131010", "HOVER": "#2E2520",
        "DANGER_BG": "#371C1C", "DANGER_BORDER": "#71403A", "DANGER_BG_HOVER": "#462424",
        "OK_BG": "#2B341C", "WARN_BG": "#372C16", "HERO_TOP": "#2A201A",
        "BRAND_A": "#C99860", "BRAND_B": "#B67F58", "GLOW_A": "#C99860", "GLOW_B": "#B67F58",
        "GLOW_ALPHA_A": 38, "GLOW_ALPHA_B": 25,
        "C1": "#C99860", "C2": "#B67F58", "C3": "#9EBB6E", "C4": "#8FA6C9",
    },
    "ARCTIC": {
        **_BASE,
        "BG": "#E9EEF4", "PANEL": "#F7F9FC", "PANEL_ALT": "#F0F3F8", "BORDER": "#D7E0EA", "BORDER_HI": "#B9C7D8",
        "TEXT": "#243043", "TEXT_DIM": "#5F6E82", "ACCENT": "#3B7DC4", "ACCENT_HOVER": "#5593DB",
        "ACCENT_TINT": "#E0ECFB", "ACCENT_PRESSED": "#2D62A6", "ON_ACCENT": "#FFFFFF",
        "DANGER": "#D24A4F", "OK": "#2E9E6B", "WARN": "#C0801E",
        "SIDEBAR_TOP": "#FFFFFF", "SIDEBAR_BOTTOM": "#F2F6FA", "HOVER": "#E8EEF6",
        "DANGER_BG": "#F9E4E4", "DANGER_BORDER": "#E2AEB2", "DANGER_BG_HOVER": "#F6D6D7",
        "OK_BG": "#E0F3E9", "WARN_BG": "#FAF0DA", "HERO_TOP": "#DCE8F7",
        "BRAND_A": "#3B7DC4", "BRAND_B": "#6376C9", "GLOW_A": "#3B7DC4", "GLOW_B": "#6376C9",
        "GLOW_ALPHA_A": 40, "GLOW_ALPHA_B": 26,
        "C1": "#3B7DC4", "C2": "#5A6FC4", "C3": "#2E9E6B", "C4": "#C0801E",
    },
    "IVORY": {
        **_BASE,
        "BG": "#F2EEE6", "PANEL": "#FBF8F2", "PANEL_ALT": "#F4F0E7", "BORDER": "#E2DBCB", "BORDER_HI": "#C9BFA8",
        "TEXT": "#33302A", "TEXT_DIM": "#706858", "ACCENT": "#AB7A40", "ACCENT_HOVER": "#C78F55",
        "ACCENT_TINT": "#F4E6D4", "ACCENT_PRESSED": "#8E5F2E", "ON_ACCENT": "#FFFFFF",
        "DANGER": "#C24B46", "OK": "#5F9A5B", "WARN": "#A87612",
        "SIDEBAR_TOP": "#FFFFFF", "SIDEBAR_BOTTOM": "#F5F0E6", "HOVER": "#ECE5D8",
        "DANGER_BG": "#F8E0DF", "DANGER_BORDER": "#DFAEAB", "DANGER_BG_HOVER": "#F4D1CF",
        "OK_BG": "#E2F0DF", "WARN_BG": "#F7EDCF", "HERO_TOP": "#EFDCC4",
        "BRAND_A": "#AB7A40", "BRAND_B": "#8A7A5C", "GLOW_A": "#AB7A40", "GLOW_B": "#8A7A5C",
        "GLOW_ALPHA_A": 34, "GLOW_ALPHA_B": 22,
        "C1": "#A8743B", "C2": "#8A7A5C", "C3": "#5F9A5B", "C4": "#A87612",
    },
    "MONO": {
        **_BASE,
        "BG": "#F4F4F5", "PANEL": "#FFFFFF", "PANEL_ALT": "#F7F7F8", "BORDER": "#DCDCE0", "BORDER_HI": "#C0C0C6",
        "TEXT": "#1C1C1E", "TEXT_DIM": "#71717A", "ACCENT": "#3F3F46", "ACCENT_HOVER": "#63636C",
        "ACCENT_TINT": "#ECECEF", "ACCENT_PRESSED": "#27272A", "ON_ACCENT": "#FFFFFF",
        "DANGER": "#C23B3B", "OK": "#3E9E52", "WARN": "#A87900",
        "SIDEBAR_TOP": "#FFFFFF", "SIDEBAR_BOTTOM": "#F4F4F5", "HOVER": "#EAEAEC",
        "DANGER_BG": "#F6E2E2", "DANGER_BORDER": "#DFB3B3", "DANGER_BG_HOVER": "#F1D3D3",
        "OK_BG": "#E1F1E3", "WARN_BG": "#F5EDCF", "HERO_TOP": "#EBEBEE",
        "BRAND_A": "#3F3F46", "BRAND_B": "#86868E", "GLOW_A": "#3F3F46", "GLOW_B": "#86868E",
        "GLOW_ALPHA_A": 30, "GLOW_ALPHA_B": 20,
        "C1": "#52525B", "C2": "#86868E", "C3": "#A1A1AA", "C4": "#C0C0C6",
    },
    "SAGE": {
        **_BASE,
        "BG": "#EDF0E8", "PANEL": "#F9FAF5", "PANEL_ALT": "#F2F4ED", "BORDER": "#E0E3D6", "BORDER_HI": "#C3C9B7",
        "TEXT": "#2B2F26", "TEXT_DIM": "#666D5F", "ACCENT": "#6E9363", "ACCENT_HOVER": "#89AD7D",
        "ACCENT_TINT": "#E6EEDF", "ACCENT_PRESSED": "#54764C", "ON_ACCENT": "#FFFFFF",
        "DANGER": "#C1504C", "OK": "#5E9363", "WARN": "#A17B1E",
        "SIDEBAR_TOP": "#FFFFFF", "SIDEBAR_BOTTOM": "#F0F3EA", "HOVER": "#E7EBE0",
        "DANGER_BG": "#F7E2E0", "DANGER_BORDER": "#DFAFAB", "DANGER_BG_HOVER": "#F2D3D1",
        "OK_BG": "#DFEFE0", "WARN_BG": "#F6EDCF", "HERO_TOP": "#E7EDDD",
        "BRAND_A": "#6E9363", "BRAND_B": "#7C8E70", "GLOW_A": "#6E9363", "GLOW_B": "#7C8E70",
        "GLOW_ALPHA_A": 34, "GLOW_ALPHA_B": 22,
        "C1": "#6E9363", "C2": "#7C8E70", "C3": "#A97C50", "C4": "#4E8EA0",
    },
    "CYBER": {
        **_BASE,
        "BG": "#0B0F12", "PANEL": "#12181D", "PANEL_ALT": "#1A2228", "BORDER": "#2A343C", "BORDER_HI": "#40505C",
        "TEXT": "#E7F2F4", "TEXT_DIM": "#84A0A8", "ACCENT": "#2FC4BA", "ACCENT_HOVER": "#52D9D0",
        "ACCENT_TINT": "#173836", "ACCENT_PRESSED": "#1E9E96", "ON_ACCENT": "#032826",
        "DANGER": "#E04F6B", "OK": "#3FC98E", "WARN": "#D3A04C",
        "SIDEBAR_TOP": "#10161A", "SIDEBAR_BOTTOM": "#0A0D10", "HOVER": "#1F2A30",
        "DANGER_BG": "#3A1C24", "DANGER_BORDER": "#7A3A48", "DANGER_BG_HOVER": "#4A232D",
        "OK_BG": "#123423", "WARN_BG": "#332A14", "HERO_TOP": "#16292E",
        "BRAND_A": "#2FC4BA", "BRAND_B": "#B060C8", "GLOW_A": "#2FC4BA", "GLOW_B": "#B060C8",
        "GLOW_ALPHA_A": 44, "GLOW_ALPHA_B": 30,
        "C1": "#2FC4BA", "C2": "#B060C8", "C3": "#3FC98E", "C4": "#D3A04C",
    },
    "INDUSTRIAL": {
        **_BASE,
        "BG": "#131416", "PANEL": "#1A1C1F", "PANEL_ALT": "#222529", "BORDER": "#31363C", "BORDER_HI": "#474E57",
        "TEXT": "#EDEEF1", "TEXT_DIM": "#8A9099", "ACCENT": "#DC9A3C", "ACCENT_HOVER": "#EDB35E",
        "ACCENT_TINT": "#3A2D1A", "ACCENT_PRESSED": "#B47E2C", "ON_ACCENT": "#1E1508",
        "DANGER": "#D9585E", "OK": "#57B88B", "WARN": "#E0A33C",
        "SIDEBAR_TOP": "#17181B", "SIDEBAR_BOTTOM": "#101113", "HOVER": "#26292E",
        "DANGER_BG": "#351A1E", "DANGER_BORDER": "#6E3A40", "DANGER_BG_HOVER": "#432226",
        "OK_BG": "#133022", "WARN_BG": "#362C18", "HERO_TOP": "#23272E",
        "BRAND_A": "#DC9A3C", "BRAND_B": "#C06A44", "GLOW_A": "#DC9A3C", "GLOW_B": "#C06A44",
        "GLOW_ALPHA_A": 40, "GLOW_ALPHA_B": 28,
        "C1": "#DC9A3C", "C2": "#C06A44", "C3": "#57B88B", "C4": "#6FA0C9",
    },
    "TACTICAL": {
        **_BASE,
        "BG": "#141510", "PANEL": "#1C1E17", "PANEL_ALT": "#25271E", "BORDER": "#383A2C", "BORDER_HI": "#4F5240",
        "TEXT": "#ECEBDF", "TEXT_DIM": "#979783", "ACCENT": "#8BA04E", "ACCENT_HOVER": "#A6BC68",
        "ACCENT_TINT": "#2E3524", "ACCENT_PRESSED": "#6F8239", "ON_ACCENT": "#13160A",
        "DANGER": "#C85A50", "OK": "#86A86B", "WARN": "#C9A24A",
        "SIDEBAR_TOP": "#191B13", "SIDEBAR_BOTTOM": "#11120D", "HOVER": "#2A2C20",
        "DANGER_BG": "#331C1A", "DANGER_BORDER": "#6B413A", "DANGER_BG_HOVER": "#422320",
        "OK_BG": "#2C3A22", "WARN_BG": "#353019", "HERO_TOP": "#262A1C",
        "BRAND_A": "#8BA04E", "BRAND_B": "#6F8252", "GLOW_A": "#8BA04E", "GLOW_B": "#6F8252",
        "GLOW_ALPHA_A": 38, "GLOW_ALPHA_B": 25,
        "C1": "#8BA04E", "C2": "#6F8252", "C3": "#86A86B", "C4": "#C9A24A",
    },
    # --- Legacy themes restored from v1.2.2 (before the 20-palette refresh) ---
    "PURPLE": {
        **_BASE,
        "BG": "#0c0817", "PANEL": "#151026", "PANEL_ALT": "#1d1736", "BORDER": "#2b2350", "BORDER_HI": "#43377a",
        "TEXT": "#eee8ff", "TEXT_DIM": "#9d93c8", "ACCENT": "#a259ff", "ACCENT_HOVER": "#b97dff",
        "ACCENT_TINT": "#2c1d52", "ACCENT_PRESSED": "#8640dc", "SIDEBAR_TOP": "#1a1230", "SIDEBAR_BOTTOM": "#110b22",
        "HOVER": "#241c42", "HERO_TOP": "#2b1b52", "BRAND_A": "#c27dff", "BRAND_B": "#ff4fd8",
        "GLOW_A": "#a259ff", "GLOW_B": "#ff4fd8", "C1": "#a259ff", "C2": "#ff4fd8", "C3": "#5ac8fa", "C4": "#ffb03a",
    },
    "GREEN": {
        **_BASE,
        "BG": "#08100d", "PANEL": "#0f1a15", "PANEL_ALT": "#15241d", "BORDER": "#1d3a2e", "BORDER_HI": "#2d5a47",
        "TEXT": "#e3f4ec", "TEXT_DIM": "#86aa99", "ACCENT": "#2ed39a", "ACCENT_HOVER": "#55e4b2",
        "ACCENT_TINT": "#123b2d", "ACCENT_PRESSED": "#1faa7c", "ON_ACCENT": "#04130d",
        "SIDEBAR_TOP": "#10201a", "SIDEBAR_BOTTOM": "#0b1511", "HOVER": "#1a2d24", "HERO_TOP": "#11392b",
        "BRAND_A": "#55e4b2", "BRAND_B": "#2f9bff", "GLOW_A": "#2ed39a", "GLOW_B": "#3fb950",
        "C1": "#2ed39a", "C2": "#5ac8fa", "C3": "#b6e04a", "C4": "#f0a03a",
    },
    "AMOLED": {
        **_BASE,
        "BG": "#000000", "PANEL": "#08090b", "PANEL_ALT": "#101216", "BORDER": "#1a1d24", "BORDER_HI": "#2a2f3a",
        "TEXT": "#f1f3f7", "TEXT_DIM": "#858c9a", "ACCENT": "#2f80ff", "ACCENT_HOVER": "#5a9bff",
        "ACCENT_TINT": "#0f2347", "ACCENT_PRESSED": "#1f66d6", "SIDEBAR_TOP": "#050608", "SIDEBAR_BOTTOM": "#000000",
        "HOVER": "#14171d", "DANGER_BG": "#2a0f0e", "DANGER_BORDER": "#5c2420", "DANGER_BG_HOVER": "#3a1412",
        "OK_BG": "#0e2616", "HERO_TOP": "#0d1d3d", "BRAND_A": "#5a9bff", "BRAND_B": "#7a5cff",
        "GLOW_ALPHA_A": 55, "GLOW_ALPHA_B": 35, "C1": "#2f80ff", "C2": "#9b6dff", "C3": "#19d3e0", "C4": "#ffb03a",
    },
}


def _wcag_lum(color: str) -> float:
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _wcag_contrast(a: str, b: str) -> float:
    la, lb = _wcag_lum(a), _wcag_lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _blend(a: str, b: str, t: float) -> str:
    ca = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb, strict=False))


def _readable_on(color: str, backgrounds: tuple[str, ...], minimum: float = 4.5) -> str:
    if all(_wcag_contrast(color, bg) >= minimum for bg in backgrounds):
        return color
    worst = min(backgrounds, key=lambda bg: _wcag_contrast(color, bg))
    target = "#000000" if _wcag_lum(worst) > 0.18 else "#FFFFFF"
    candidate = color
    for step in range(1, 101):
        candidate = _blend(color, target, step / 100)
        if all(_wcag_contrast(candidate, bg) >= minimum for bg in backgrounds):
            return candidate
    return candidate


for _palette in PALETTES.values():
    _surfaces = (_palette["BG"], _palette["PANEL"], _palette["PANEL_ALT"])
    for _key in ("TEXT_DIM", "ACCENT", "OK", "WARN", "DANGER"):
        _palette[_key] = _readable_on(_palette[_key], _surfaces)
    _palette["ON_ACCENT"] = _readable_on(_palette["ON_ACCENT"], (_palette["ACCENT"],))

THEME_ALIASES: dict[str, str] = {
    "MATRIX": "CYBER",
    "CYBERPUNK": "CYBER",
    "NORD": "MIDNIGHT",
    "TOKYO_NIGHT": "MIDNIGHT",
    "DRACULA": "AUBERGINE",
    "GRUVBOX": "ESPRESSO",
    "MONOKAI": "GRAPHITE",
    "NEON_PULSE": "TITANIUM",
    "DARK": "GRAPHITE",
    "ELECTRIC": "GRAPHITE",
    "MINIMAL_DARK": "GRAPHITE",
    "NEXUS": "TRUE_BLACK",
    "SLATE": "MIDNIGHT",
    "COBALT": "MIDNIGHT",
    "DEEP_TEAL": "CYBER",
    "PERFORMANCE_RED": "BURGUNDY",
    "COPPER": "ESPRESSO",
    "LIGHT": "ARCTIC",
}

THEME_LABELS: dict[str, str] = {
    "GRAPHITE": "Graphite",
    "TRUE_BLACK": "True Black",
    "TITANIUM": "Titanium",
    "FOREST": "Forest",
    "BURGUNDY": "Burgundy",
    "MIDNIGHT": "Midnight",
    "AUBERGINE": "Aubergine",
    "ESPRESSO": "Espresso",
    "ARCTIC": "Arctic",
    "IVORY": "Ivory",
    "MONO": "Mono",
    "SAGE": "Sage",
    "CYBER": "Cyber",
    "INDUSTRIAL": "Industrial",
    "TACTICAL": "Tactical",
    "PURPLE": "Purple Neon",
    "GREEN": "Green Nature",
    "AMOLED": "AMOLED Neon",
}

BG: str
PANEL: str
PANEL_ALT: str
BORDER: str
BORDER_HI: str
TEXT: str
TEXT_DIM: str
ACCENT: str
ACCENT_HOVER: str
ACCENT_TINT: str
ACCENT_PRESSED: str
ON_ACCENT: str
DANGER: str
OK: str
WARN: str
SIDEBAR_TOP: str
SIDEBAR_BOTTOM: str
HOVER: str
DANGER_BG: str
DANGER_BORDER: str
DANGER_BG_HOVER: str
OK_BG: str
WARN_BG: str
HERO_TOP: str
BRAND_A: str
BRAND_B: str
GLOW_A: str
GLOW_B: str
GLOW_ALPHA_A: int
GLOW_ALPHA_B: int
C1: str
C2: str
C3: str
C4: str


DEFAULT_THEME = "TITANIUM"


def saved_theme() -> str:
    raw: str | None = None
    try:
        from app.settings import data_root

        raw_path = data_root() / "settings.json"
        if raw_path.exists():
            import json

            raw = str(json.loads(raw_path.read_text(encoding="utf-8")).get("theme") or "").strip() or None
    except Exception:
        raw = None
    if not raw:
        try:
            from app.settings import SettingsService

            raw = str(SettingsService().get("theme"))
        except Exception:
            raw = None
    name = (raw or DEFAULT_THEME).upper()
    name = THEME_ALIASES.get(name, name)
    return name if name in PALETTES else DEFAULT_THEME


CURRENT_THEME: str = globals().get("CURRENT_THEME") or saved_theme()
if CURRENT_THEME not in PALETTES:
    CURRENT_THEME = saved_theme()
globals().update(PALETTES[CURRENT_THEME])


def set_theme(name: str) -> str:
    """Switch the active theme live: update module globals + application styling."""
    global CURRENT_THEME

    name = THEME_ALIASES.get(name, name)
    if name not in PALETTES:
        name = DEFAULT_THEME
    CURRENT_THEME = name
    globals().update(PALETTES[CURRENT_THEME])
    return CURRENT_THEME

UI_FONTS = '"Geist", "Segoe UI Variable Text", "Segoe UI", sans-serif'
MONO_FONTS = '"Geist Mono", "Cascadia Mono", "Consolas", monospace'
UI_FONT_FAMILIES = ["Geist", "Segoe UI Variable Text", "Segoe UI", "Arial", "Helvetica", "sans-serif"]
MONO_FONT_FAMILIES = ["Geist Mono", "Cascadia Mono", "Consolas", "monospace"]

FONT_UI = UI_FONTS
FONT_DISPLAY = UI_FONTS
FONT_MONO = MONO_FONTS

# Shared motion timings (ms): short UI changes feel immediate, value counters
# stay readable, and the status pill keeps its slow HUD breath.
MOTION_FAST = 170
MOTION_BASE = 180
MOTION_VALUE = 380
MOTION_AMOUNT = 600
MOTION_PULSE = 1600

# UI scale is a percentage (100–150%). Like CURRENT_THEME it survives module
# reloads, because apply_theme() re-imports every UI module after a palette switch.
if "UI_SCALE" not in globals():
    UI_SCALE = int(os.environ.get("PCOPTIMIZER_UI_SCALE", 100))
UI_SCALE = max(100, min(150, int(UI_SCALE)))
BASE_FONT_SCALE = 1.12
FONT_SCALE = BASE_FONT_SCALE * UI_SCALE / 100
BASE_FONT_PX = round(13 * FONT_SCALE)


def fs(px: int) -> int:
    """Scale a design-time font size (px) by the active FONT_SCALE."""
    return max(1, round(px * FONT_SCALE))


# Layout grows at half the font rate: large text must not push the UI into
# huge empty cards, but paddings/heights still have to keep up with it.
LAYOUT_SCALE = 1 + (UI_SCALE - 100) / 200


def ls(px: int) -> int:
    """Scale a design-time layout size (px) by the active LAYOUT_SCALE."""
    return max(1, round(px * LAYOUT_SCALE))


# --- Type scale ------------------------------------------------------------
# One source of truth for every font size in the app. The values are final
# device pixels (design px already multiplied by FONT_SCALE), so the QSS and
# the inline styles use exactly the same numbers. Pages must pick a role from
# this scale instead of inventing a number - that is what keeps the UI even.
T_HERO      = fs(44)  # hero number (welcome / score) — tightened from 40
T_VALUE     = fs(32)  # big card value — tightened from 30
T_TITLE     = fs(24)  # page title — tightened from 26
T_H1        = fs(19)  # section heading — tightened from 20
T_H2        = fs(15)  # sub heading — tightened from 16
T_LEAD      = fs(14)  # emphasised body — tightened from 15
T_BODY      = fs(13)  # default text, page description, buttons
T_BRAND     = fs(14)  # brand wordmark
T_SMALL     = fs(12)  # table cells, small labels
T_CAPTION   = fs(11)  # captions, units, timestamps
T_MICRO     = fs(10)  # badges, ring captions

# --- Tracking (letter-spacing) --------------------------------------------
# Tracking is a per-role design decision, never a per-widget guess. Large
# display text tightens; small uppercase eyebrows open up; body stays neutral.
# Every QSS rule below must read one of these instead of a raw em value.
TRACK_TIGHT   = "-0.02em"  # page titles, hero/value numbers, greeting
TRACK_SNUG    = "-0.01em"  # section headings (H1/H2), headings
TRACK_NORMAL  = "0em"      # body, descriptions, rows
TRACK_LABEL   = "0.02em"   # secondary card text (sub)
TRACK_EYEBROW = "0.06em"   # uppercase card/section titles, table headers
TRACK_TAG     = "0.14em"   # mono status tags (hudTag)


def set_ui_scale(percent: int) -> int:
    """Set the interface scale (100–150%) and refresh every derived token."""
    global UI_SCALE, FONT_SCALE, LAYOUT_SCALE, BASE_FONT_PX
    global T_HERO, T_VALUE, T_TITLE, T_H1, T_H2, T_LEAD, T_BODY, T_BRAND, T_SMALL, T_CAPTION, T_MICRO
    global NAV_WIDTH, SIDEBAR_WIDTH, SIDEBAR_COMPACT_WIDTH, TOPBAR_HEIGHT, ICON_SIZE
    global AVATAR_SIZE, AVATAR_BOX_SIZE, STATUS_HEIGHT, CONTROL_HEIGHT, LOGO_SIZE, NAV_ICON_SIZE
    global TOPBAR_ICON_PAD, TOPBAR_PAD_X
    global PAGE_MARGINS, PAGE_SPACING, CARD_PADDING
    global RADIUS_SM, RADIUS_MD, RADIUS_LG, RADIUS_XL
    global SPACING_XS, SPACING_SM, SPACING_MD, SPACING_LG, SPACING_XL, SPACING_XXL
    global PADDING_SM, PADDING_MD, PADDING_LG, PADDING_XL
    global CARD_SPACING, CARD_GAP
    UI_SCALE = max(100, min(150, int(percent)))
    FONT_SCALE = BASE_FONT_SCALE * UI_SCALE / 100
    LAYOUT_SCALE = 1 + (UI_SCALE - 100) / 200
    BASE_FONT_PX = round(13 * FONT_SCALE)
    T_HERO, T_VALUE, T_TITLE = fs(44), fs(32), fs(24)
    T_H1, T_H2, T_LEAD = fs(19), fs(15), fs(14)
    T_BODY, T_BRAND = fs(13), fs(14)
    T_SMALL, T_CAPTION, T_MICRO = fs(12), fs(11), fs(10)
    NAV_WIDTH = ls(232)
    SIDEBAR_WIDTH = ls(238)
    SIDEBAR_COMPACT_WIDTH = ls(64)
    ICON_SIZE = ls(18)
    AVATAR_SIZE = ls(24)
    AVATAR_BOX_SIZE = ls(36)
    STATUS_HEIGHT = ls(28)
    CONTROL_HEIGHT = ls(36)
    LOGO_SIZE = ls(36)
    NAV_ICON_SIZE = ls(18)
    TOPBAR_ICON_PAD = ls(6)
    TOPBAR_PAD_X = ls(28)
    TOPBAR_HEIGHT = max(ls(68), T_H2 + T_SMALL + ls(16))
    PAGE_MARGINS = tuple(ls(v) for v in (40, 32, 40, 32))
    PAGE_SPACING = ls(12)
    CARD_PADDING = ls(16)
    RADIUS_SM, RADIUS_MD = ls(6), ls(10)
    RADIUS_LG, RADIUS_XL = ls(12), ls(16)
    SPACING_XS, SPACING_SM = ls(4), ls(8)
    SPACING_MD, SPACING_LG, SPACING_XL = ls(12), ls(16), ls(24)
    SPACING_XXL = ls(32)
    PADDING_SM, PADDING_MD = ls(8), ls(12)
    PADDING_LG, PADDING_XL = ls(16), ls(24)
    CARD_SPACING, CARD_GAP = ls(8), ls(16)
    return UI_SCALE


# --- Canonical layout scale -------------------------------------------------
# Every page must use these so cards, paddings and headers share one rhythm.
# Strict 4px grid at 100%: 4, 8, 12, 16, 20, 24, 32, 40, 48
NAV_WIDTH = ls(232)
SIDEBAR_WIDTH = ls(238)
SIDEBAR_COMPACT_WIDTH = ls(64)
ICON_SIZE = ls(18)
AVATAR_SIZE = ls(24)
AVATAR_BOX_SIZE = ls(36)
STATUS_HEIGHT = ls(28)
CONTROL_HEIGHT = ls(36)
LOGO_SIZE = ls(36)
NAV_ICON_SIZE = ls(18)
TOPBAR_ICON_PAD = ls(6)
TOPBAR_PAD_X = ls(28)
TOPBAR_HEIGHT = max(ls(68), T_H2 + T_SMALL + ls(16))

PAGE_MARGINS = tuple(ls(v) for v in (40, 32, 40, 32))
PAGE_SPACING = ls(12)
CARD_PADDING = ls(16)

RADIUS_SM, RADIUS_MD = ls(6), ls(10)
RADIUS_LG, RADIUS_XL = ls(12), ls(16)

SPACING_XS, SPACING_SM = ls(4), ls(8)
SPACING_MD, SPACING_LG, SPACING_XL = ls(12), ls(16), ls(24)
SPACING_XXL = ls(32)  # page-level gaps and large empty-state margins

PADDING_SM, PADDING_MD = ls(8), ls(12)
PADDING_LG, PADDING_XL = ls(16), ls(24)

CARD_SPACING, CARD_GAP = ls(8), ls(16)


def _fonts_dir():
    import sys as _sys
    from pathlib import Path

    base = Path(getattr(_sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / "assets" / "fonts"


def load_fonts() -> list[str]:
    """Register the bundled Geist / Geist Mono files (OFL) so the UI looks the same on every PC."""
    from PySide6.QtGui import QFontDatabase

    loaded: list[str] = []
    folder = _fonts_dir()
    if folder.is_dir():
        for path in sorted(folder.glob("*.ttf")):
            if QFontDatabase.addApplicationFont(str(path)) >= 0:
                loaded.append(path.name)
    return loaded


def _set_global_fonts() -> None:
    """Set global font preferences for consistent UI appearance across platforms."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return

    font = QFont()
    font.setFamilies(UI_FONT_FAMILIES)
    font.setPixelSize(BASE_FONT_PX)
    font.setWeight(QFont.Weight.Medium)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)

    # Set application-wide font
    if hasattr(app, "setFont"):
        app.setFont(font)

    # Load custom fonts for consistent appearance
    load_fonts()

    # Set monospace font for numeric values
    mono_font = QFont()
    mono_font.setFamilies(MONO_FONT_FAMILIES)
    mono_font.setPixelSize(BASE_FONT_PX)
    mono_font.setWeight(QFont.Weight.Medium)
    mono_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)


def _mix(a: str, b: str, t: float) -> str:
    """Blend two #RRGGBB colors: t=0 -> a, t=1 -> b."""
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i : i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i : i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb, strict=False))


# Secondary buttons must stand out from the panel (border >= ~2.5:1), in every theme.
BTN_FILL = _mix(PANEL_ALT, TEXT, 0.05)
BTN_FILL_HOVER = _mix(PANEL_ALT, TEXT, 0.11)
BTN_BORDER = _mix(PANEL, TEXT_DIM, 0.58)


def _luminance(hex_color: str) -> float:
    """Perceived brightness (0-255) of a #RRGGBB colour."""
    c = hex_color.lstrip("#")
    r, g, b = (int(c[i : i + 2], 16) for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


def card_shadow(widget, blur: int = 16, dy: int = 3):
    """Soft drop shadow for large cards.

    Deliberately NOT applied to table rows: shadows on hundreds of cells are
    expensive and make dense tables unreadable. The shadow strength follows the
    palette, so light themes get a subtle one instead of a black halo.
    """
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QGraphicsDropShadowEffect

    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    color = QColor(0, 0, 0)
    color.setAlpha(40 if _luminance(BG) > 150 else 90)
    effect.setColor(color)
    widget.setGraphicsEffect(effect)
    return effect


_OVERLAY_CLS = None


def _overlay_class():
    """Build (once) the Qt widget that paints HUD corner brackets."""
    global _OVERLAY_CLS
    if _OVERLAY_CLS is not None:
        return _OVERLAY_CLS

    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QColor, QPainter, QPen
    from PySide6.QtWidgets import QWidget

    class _BracketOverlay(QWidget):
        """Cyber-HUD corner brackets painted over the parent card.

        Cheap by design: one transparent child that tracks the parent's
        geometry, no extra layout items.
        """

        def __init__(self, parent, arm: int = 16, width: float = 2.0, inset: int = 5, color: str | None = None) -> None:
            super().__init__(parent)
            self._arm = arm
            self._width = width
            self._inset = inset
            self._color = QColor(color or _mix(ACCENT, BORDER_HI, 0.15))
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            parent.installEventFilter(self)
            self.setGeometry(parent.rect())
            self.show()

        def eventFilter(self, obj, event) -> bool:
            parent = self.parent()
            if event.type() == QEvent.Type.Resize and isinstance(parent, QWidget):
                self.setGeometry(parent.rect())
            return False

        def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(self._color, self._width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            i, a = self._inset, self._arm
            w, h = self.width(), self.height()
            # top-left, top-right, bottom-left, bottom-right
            painter.drawLine(i, i, i + a, i)
            painter.drawLine(i, i, i, i + a)
            painter.drawLine(w - i - a, i, w - i, i)
            painter.drawLine(w - i, i, w - i, i + a)
            painter.drawLine(i, h - i - a, i, h - i)
            painter.drawLine(i, h - i, i + a, h - i)
            painter.drawLine(w - i, h - i - a, w - i, h - i)
            painter.drawLine(w - i - a, h - i, w - i, h - i)

    _OVERLAY_CLS = _BracketOverlay
    return _OVERLAY_CLS


def hud_brackets(widget, arm: int = 16, width: float = 2.0, inset: int = 5, color: str | None = None):
    """Attach HUD corner brackets to a card-like widget."""
    return _overlay_class()(widget, arm=arm, width=width, inset=inset, color=color)


def set_mono(widget, size: int | None = None, weight=None, spacing_pct: float = 6.0) -> None:
    """Apply the bundled monospace with letter-spacing (numbers, tags, indices)."""
    from PySide6.QtGui import QFont

    base = widget.font()
    font = QFont(base)
    font.setFamilies(MONO_FONT_FAMILIES)
    if size is not None:
        font.setPixelSize(size)
    elif base.pixelSize() > 0:
        font.setPixelSize(base.pixelSize())
    if weight is not None:
        font.setWeight(weight)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100.0 + spacing_pct)
    widget.setFont(font)


def _chevron_path(color: str) -> str:
    """Render a small down-chevron PNG (for combo boxes) and return its path for QSS url()."""
    import tempfile
    from pathlib import Path

    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF

    path = Path(tempfile.gettempdir()) / f"pcopt_chevron_{color.lstrip('#')}.png"
    img = QImage(24, 24, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 2.4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(6, 9), QPointF(12, 15), QPointF(18, 9)]))
    p.end()
    img.save(str(path))
    return path.as_posix()


def build_stylesheet() -> str:
    CHEVRON = _chevron_path(TEXT_DIM)
    # Ensure design tokens available for f-strings
    _tok = {
        "RADIUS_SM": RADIUS_SM, "RADIUS_MD": RADIUS_MD, "RADIUS_LG": RADIUS_LG, "RADIUS_XL": RADIUS_XL,
        "SPACING_XS": SPACING_XS, "SPACING_SM": SPACING_SM, "SPACING_MD": SPACING_MD, "SPACING_LG": SPACING_LG, "SPACING_XL": SPACING_XL,
        "PADDING_SM": PADDING_SM, "PADDING_MD": PADDING_MD, "PADDING_LG": PADDING_LG, "PADDING_XL": PADDING_XL,
    }
    qss = f"""
* {{
    font-family: {FONT_UI};
    font-size: {T_BODY}px;
    color: {TEXT};
}}
QMainWindow, QWidget#root {{
    background: {BG};
}}
QWidget#sidebar {{
    background: {PANEL};
    border-right: 1px solid {BORDER};
}}
QScrollArea#navScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#navScroll QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0;
}}
QScrollArea#navScroll QScrollBar::handle:vertical {{
    background: {BORDER};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollArea#navScroll QScrollBar::handle:vertical:hover {{
    background: {BORDER_HI};
}}
QScrollArea#navScroll QScrollBar::add-line:vertical,
QScrollArea#navScroll QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollArea#navScroll QScrollBar::add-page:vertical,
QScrollArea#navScroll QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QLabel#brand {{
    font-size: {T_LEAD}px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#brandSub {{
    font-size: {T_SMALL}px;
    color: {TEXT_DIM};
}}
QPushButton[nav="true"] {{
    background: transparent;
    border: none;
    border-radius: 9px;
    font-family: {FONT_UI};
    color: {TEXT_DIM};
    text-align: left;
    padding: 7px 14px 7px 14px;
    margin: 1px 10px;
    font-size: {T_BODY}px;
    font-weight: 500;
    letter-spacing: {TRACK_NORMAL};
}}
QPushButton[nav="true"][hot="true"] {{
    background: {PANEL_ALT};
    color: {TEXT};
}}
QPushButton[nav="true"][compact="true"] {{
    text-align: center;
    padding: 7px 0px;
    margin: 1px 8px;
}}
QPushButton[nav="true"]:focus {{
    border: none;
    outline: none;
}}
QPushButton[nav="true"]:checked, QPushButton[nav="true"]:checked:focus, QPushButton[nav="true"]:checked:hover {{
    background: {ACCENT_TINT};
    border: none;
    border-left: 3px solid {ACCENT};
    border-radius: 9px;
    color: {ACCENT};
    font-weight: 600;
    padding-left: 11px;
    letter-spacing: {TRACK_NORMAL};
}}
QPushButton[nav="true"][compact="true"]:checked,
QPushButton[nav="true"][compact="true"]:checked:focus,
QPushButton[nav="true"][compact="true"]:checked:hover {{
    padding-left: 0px;
}}
QPushButton[navGroup="true"] {{
    background: transparent;
    border: none;
    border-top: 1px solid {BORDER};
    border-radius: 0;
    font-family: {FONT_UI};
    color: {TEXT_DIM};
    text-align: left;
    padding: {SPACING_MD}px 14px {SPACING_XS}px 14px;
    margin: 8px 10px 3px 10px;
    font-size: {T_CAPTION}px;
    font-weight: 700;
    letter-spacing: {TRACK_EYEBROW};
}}
QPushButton[navGroup="true"]:hover,
QPushButton[navGroup="true"]:checked {{
    color: {ACCENT};
}}
QPushButton[navGroup="true"][compact="true"] {{
    text-align: center;
    padding: 3px 0;
    margin: 5px 8px 2px 8px;
    font-size: {T_MICRO}px;
    letter-spacing: {TRACK_NORMAL};
}}
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 0px;
}}
QScrollBar::handle:vertical {{
    background: {BORDER};
    min-height: 24px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical:hover {{
    background: {BORDER_HI};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QWidget#sidebarFooter {{
    border-top: 1px solid {BORDER};
}}
QLabel#footerText {{
    color: {TEXT_DIM};
    font-size: {T_SMALL}px;
    padding: 12px 18px;
}}
QWidget#page {{
    background: transparent;
}}
QWidget#page QScrollArea, QWidget#page QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget {{
    background: transparent;
    border: none;
}}
QFrame#card {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_LG}px;
}}
QLabel#cardValue, QLabel#gaugeValue, QLabel#heroValue, QLabel#ringValue, QLabel#clock, QLabel#scoreValue, QLabel#statValue {{
    font-family: {FONT_MONO};
    letter-spacing: {TRACK_SNUG};
}}
QLabel#pageTitle, QLabel#welcome, QLabel#heroValue, QLabel#scoreValue {{
    font-family: {FONT_UI};
}}
QLabel#pageTitle {{
    font-size: {T_TITLE}px;
    font-weight: 700;
    color: {TEXT};
    letter-spacing: {TRACK_TIGHT};
}}
QLabel#pageDesc {{
    font-size: {T_BODY}px;
    color: {TEXT_DIM};
    letter-spacing: {TRACK_NORMAL};
}}
QLabel#cardTitle {{
    font-family: {FONT_UI};
    font-size: {T_CAPTION}px;
    font-weight: 600;
    color: {TEXT_DIM};
    letter-spacing: {TRACK_EYEBROW};
    padding-left: {SPACING_MD}px;
}}
QLabel#cardValue {{
    font-size: {T_VALUE}px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#gaugeValue {{
    font-size: {T_VALUE}px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#gaugeTitle {{
    font-size: {T_H2}px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#iconTile {{
    background: {ACCENT_TINT};
    border-radius: {RADIUS_MD}px;
}}
QLabel#heroValue {{
    font-size: {T_HERO}px;
    font-weight: 800;
    color: {TEXT};
}}
QLabel#welcome {{
    font-size: {T_VALUE}px;
    font-weight: 700;
    color: {TEXT};
    letter-spacing: {TRACK_TIGHT};
}}
QLabel#tileTitle {{
    font-size: {T_BODY}px;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#tileArrow {{
    font-size: {T_H1}px;
    color: {TEXT_DIM};
}}
QLabel#greeting {{
    font-size: {T_H1}px;
    font-weight: 800;
    color: {TEXT};
    letter-spacing: {TRACK_TIGHT};
}}
QLabel#verdict {{
    font-size: {T_BODY}px;
    color: {TEXT_DIM};
    letter-spacing: {TRACK_NORMAL};
}}
QPushButton#linkButton {{
    background: transparent;
    border: none;
    padding: 4px 0;
    color: {ACCENT};
    font-weight: 600;
    text-align: left;
}}
QPushButton#linkButton:hover {{
    color: {ACCENT_HOVER};
    background: transparent;
}}
QPushButton[tile="true"] {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_LG}px;
    text-align: left;
    padding: 0;
}}
QPushButton[tile="true"]:hover {{
    background: {PANEL_ALT};
    border-color: {ACCENT};
}}
QFrame#gameTile {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_LG}px;
}}
QFrame#gameTile:hover {{
    border-color: {BORDER_HI};
}}
QFrame#gameTile[selected="true"] {{
    border-color: {ACCENT};
    background: {PANEL_ALT};
}}
QLabel#tileCover {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_MD}px;
}}
QPushButton#starButton {{
    background: transparent;
    border: 1px solid {BORDER};
    border-radius: {RADIUS_SM}px;
    color: {TEXT_DIM};
    font-size: {T_LEAD}px;
    padding: 2px;
}}
QPushButton#starButton:hover {{
    border-color: {ACCENT};
    color: {WARN};
}}
QPushButton#starButton:checked {{
    color: {WARN};
    border-color: {WARN};
}}
QListWidget#historyList {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget#historyList::item {{
    color: {TEXT};
    padding: 6px 4px;
    border-bottom: 1px solid {BORDER};
}}
QListWidget#historyList::item:selected {{
    background: {ACCENT_TINT};
    color: {TEXT};
    border-radius: 6px;
}}
QFrame#commandPalette {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_HI};
    border-radius: {RADIUS_MD}px;
}}
QLineEdit#commandSearch {{
    background: {PANEL};
    border: 1px solid {BORDER_HI};
    border-radius: {RADIUS_SM}px;
    padding: {PADDING_SM}px {PADDING_MD}px;
    color: {TEXT};
    font-size: {T_BODY}px;
}}
QListWidget#commandResults {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget#commandResults::item {{
    color: {TEXT};
    padding: {PADDING_SM}px {PADDING_MD}px;
    border-radius: {RADIUS_SM}px;
}}
QListWidget#commandResults::item:selected {{
    background: {ACCENT_TINT};
    color: {TEXT};
}}
QLabel#commandHint {{
    color: {TEXT_DIM};
    font-size: {T_CAPTION}px;
}}
QFrame#notificationCenter {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_HI};
    border-radius: {RADIUS_MD}px;
}}
QLabel#notifCenterTitle {{
    color: {TEXT};
    font-size: {T_H2}px;
    font-weight: 700;
}}
QLabel#notifCenterCount {{
    color: {ACCENT};
    font-size: {T_SMALL}px;
    font-weight: 600;
}}
QComboBox#notifCenterFilter {{
    background: {PANEL};
    border: 1px solid {BORDER_HI};
    border-radius: {RADIUS_SM}px;
    padding: {PADDING_SM}px {PADDING_MD}px;
    color: {TEXT};
}}
QListWidget#notifCenterList {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget#notifCenterList::item {{
    color: {TEXT};
    padding: {PADDING_SM}px {PADDING_MD}px;
    border-radius: {RADIUS_SM}px;
}}
QListWidget#notifCenterList::item:selected {{
    background: {ACCENT_TINT};
    color: {TEXT};
}}
QLabel#notifCenterHint {{
    color: {TEXT_DIM};
    font-size: {T_CAPTION}px;
}}
QFrame#hero {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_LG}px;
}}
QLabel#ringValue {{
    font-size: {T_TITLE}px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#ringSub {{
    font-size: {T_SMALL}px;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#clock {{
    font-size: {T_H1}px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#sysStatus {{
    font-size: {T_CAPTION}px;
    font-weight: 600;
    color: {OK};
    padding: 12px 18px 2px 18px;
}}
QLabel#sysStatus[level="warn"] {{
    color: {WARN};
}}
QLabel#sysStatus[level="danger"] {{
    color: {DANGER};
}}
QPushButton[seg="true"] {{
    background: transparent;
    border: none;
    border-radius: {RADIUS_SM}px;
    padding: 4px {SPACING_MD}px;
    color: {TEXT_DIM};
    font-size: {T_SMALL}px;
}}
QPushButton[seg="true"]:hover {{
    color: {TEXT};
    background: {PANEL_ALT};
}}
QPushButton[seg="true"]:checked {{
    background: {ACCENT_TINT};
    color: {ACCENT};
    font-weight: 600;
}}
QPushButton[quick="true"] {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_MD}px;
    text-align: left;
    padding: 8px {SPACING_LG}px;
    font-weight: 600;
}}
QPushButton[quick="true"]:hover {{
    border-color: {ACCENT};
    background: {ACCENT_TINT};
}}
QLabel#scoreValue {{
    font-size: {T_HERO}px;
    font-weight: 800;
    color: {TEXT};
    background: transparent;
}}
QLabel#statValue {{
    font-size: {T_H1}px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#livePill {{
    background: {OK_BG};
    color: {OK};
    border-radius: {RADIUS_MD}px;
    padding: 3px {SPACING_MD}px;
    font-size: {T_CAPTION}px;
    font-weight: 600;
}}
QLabel#cardSub {{
    font-family: {FONT_UI};
    font-size: {T_SMALL}px;
    font-weight: 500;
    color: {TEXT_DIM};
    letter-spacing: {TRACK_LABEL};
}}
QLabel#cardRow {{
    font-family: {FONT_UI};
    font-size: {T_SMALL}px;
    font-weight: 500;
    color: {TEXT};
    letter-spacing: {TRACK_NORMAL};
}}
QLabel#errorLine {{
    color: {WARN};
    background: {WARN_BG};
    border-radius: {RADIUS_MD}px;
    padding: 6px {SPACING_MD}px;
    font-size: {T_SMALL}px;
    font-weight: 600;
}}
QLabel#gpuName {{
    font-size: {T_H2}px;
    font-weight: 700;
    color: {TEXT};
    letter-spacing: {TRACK_SNUG};
}}
QLabel#pageBadge {{
    background: {ACCENT_TINT};
    color: {ACCENT};
    border-radius: {RADIUS_SM}px;
    padding: 4px {SPACING_MD}px;
    font-size: {T_CAPTION}px;
    font-weight: 600;
}}
QStatusBar {{
    background: {PANEL};
    padding-left: 8px;
    color: {TEXT_DIM};
    border-top: 1px solid {BORDER};
}}
QStatusBar::item {{
    border: none;
}}
QWidget#topBar {{
    background: {PANEL};
    border-bottom: 1px solid {BORDER};
}}
QLabel#topBarTitle {{
    font-size: {T_H2}px;
    font-weight: 700;
    color: {TEXT};
    letter-spacing: {TRACK_SNUG};
}}
QLabel#topBarStatus {{
    font-size: {T_SMALL}px;
    font-weight: 600;
    color: {OK};
    padding: 4px {SPACING_MD}px;
    border-radius: {RADIUS_MD}px;
    background: {OK_BG};
}}
QLabel#topBarStatus[level="warn"] {{
    background: {WARN_BG};
    color: {WARN};
}}
QLabel#topBarStatus[level="danger"] {{
    background: {DANGER_BG};
    color: {DANGER};
}}
QPushButton#topBarIcon {{
    background: transparent;
    border: none;
    border-radius: {RADIUS_SM}px;
    padding: {TOPBAR_ICON_PAD}px;
}}
QPushButton#topBarIcon:hover {{
    background: {PANEL_ALT};
}}
QPushButton#topBarIcon::menu-indicator {{
    image: none;
}}
QFrame#card:hover {{
    border-color: {BORDER_HI};
}}
QFrame#card[selected="true"] {{
    border: 1px solid {ACCENT};
    background: {ACCENT_TINT};
}}
QTableWidget::item {{
    padding: {SPACING_SM}px {SPACING_MD}px;
    border-bottom: 1px solid {BORDER};
}}
QTableWidget::item:hover {{
    background: {HOVER};
}}
QTableWidget::item:selected {{
    background: {ACCENT_TINT};
    color: {TEXT};
}}
QTableWidget {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_MD}px;
    gridline-color: transparent;
    alternate-background-color: {PANEL_ALT};
    selection-background-color: {ACCENT_TINT};
    selection-color: {TEXT};
    padding: 4px;
}}
QHeaderView::section {{
    background: {PANEL};
    color: {TEXT_DIM};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: {SPACING_MD}px {SPACING_MD}px;
    font-family: {FONT_UI};
    font-size: {T_SMALL}px;
    font-weight: 600;
    text-align: left;
    letter-spacing: {TRACK_EYEBROW};
}}
QLineEdit {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_SM}px;
    padding: 5px {SPACING_MD}px;
    selection-background-color: {ACCENT};
    selection-color: #ffffff;
}}
QLineEdit#qt_spinbox_lineedit {{
    background: transparent;
    border: none;
    padding: 0px;
}}
QLineEdit:focus {{
    border-color: {ACCENT};
}}
QPushButton[secondary="true"] {{
    background: {BTN_FILL};
    border: 1px solid {BTN_BORDER};
    border-radius: {RADIUS_MD}px;
    padding: {SPACING_SM}px {SPACING_LG}px;
    color: {TEXT};
}}
QPushButton[secondary="true"]:hover {{
    border-color: {ACCENT};
}}
QPushButton[compact="true"] {{
    padding: 4px {SPACING_MD}px;
    border-radius: {RADIUS_SM}px;
}}
QPushButton[danger="true"] {{
    background: {DANGER_BG};
    color: {DANGER};
    border: 1px solid {DANGER_BORDER};
    border-radius: {RADIUS_MD}px;
    padding: {SPACING_SM}px {SPACING_LG}px;
    font-weight: 600;
}}
QPushButton[danger="true"][compact="true"] {{
    padding: 4px {SPACING_MD}px;
    border-radius: {RADIUS_SM}px;
}}
QPushButton[danger="true"]:hover {{
    background: {DANGER_BG_HOVER};
}}
QPushButton[danger="true"]:disabled {{
    background: {PANEL_ALT};
    color: {TEXT_DIM};
    border: 1px solid {BORDER};
}}
QPushButton {{
    background: {BTN_FILL};
    color: {TEXT};
    border: 1px solid {BTN_BORDER};
    border-radius: {RADIUS_MD}px;
    font-size: {T_BODY}px;
    font-weight: 600;
    padding: {SPACING_SM}px {SPACING_LG}px;
    font-weight: 600;
}}
QPushButton:hover {{
    border-color: {ACCENT};
    background: {BTN_FILL_HOVER};
}}
QPushButton:pressed {{
    background: {ACCENT_TINT};
    border-color: {ACCENT};
}}
QPushButton:disabled {{
    color: {TEXT_DIM};
    background: transparent;
    border-color: {BORDER};
}}
QPushButton:focus {{
    outline: none;
    border-color: {ACCENT};
}}
QPushButton[primary="true"] {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: {ON_ACCENT};
    font-weight: 600;
    padding: {SPACING_SM}px {SPACING_XL}px;
}}
QPushButton[primary="true"]:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton[primary="true"]:pressed {{
    background: {ACCENT_PRESSED};
    border-color: {ACCENT_PRESSED};
}}
QPushButton[primary="true"]:disabled {{
    background: {ACCENT_TINT};
    border-color: transparent;
    color: {TEXT_DIM};
}}
QToolTip {{
    background: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER_HI};
    padding: 5px 8px;
}}
QCheckBox {{
    spacing: {SPACING_SM}px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: {RADIUS_SM}px;
    border: 1px solid {BORDER_HI};
    background: {PANEL_ALT};
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QComboBox, QSpinBox {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_SM}px;
    padding: 5px {SPACING_MD}px;
    min-height: 24px;
}}
QComboBox {{
    padding-right: 28px;
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
    subcontrol-origin: padding;
    subcontrol-position: center right;
}}
QComboBox::down-arrow {{
    image: url({CHEVRON});
    width: 12px;
    height: 12px;
}}
QComboBox:hover, QSpinBox:hover, QComboBox:focus, QSpinBox:focus {{
    border-color: {ACCENT};
}}
QComboBox QAbstractItemView {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_HI};
    border-radius: {RADIUS_SM}px;
    padding: 4px;
    selection-background-color: {ACCENT_TINT};
    selection-color: {TEXT};
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    min-height: 30px;
    padding: 2px {SPACING_MD}px;
    border-radius: {RADIUS_SM}px;
    color: {TEXT};
}}
QComboBox QAbstractItemView::item:selected {{
    background: {ACCENT_TINT};
    color: {TEXT};
}}
QComboBox QAbstractItemView::item:hover {{
    background: {HOVER};
}}
QMenu {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_HI};
    border-radius: {RADIUS_SM}px;
    padding: 4px;
}}
QMenu::item {{
    padding: 7px 18px;
    border-radius: {RADIUS_SM}px;
}}
QMenu::item:selected {{
    background: {ACCENT_TINT};
}}
QLabel#navSection {{
    font-size: {T_CAPTION}px;
    font-weight: 700;
    color: {TEXT_DIM};
    padding: {SPACING_LG}px {SPACING_XL}px 4px {SPACING_XL}px;
}}
QLabel#brandMark {{
    background: {ACCENT};
    color: {ON_ACCENT};
    border-radius: {RADIUS_SM}px;
    font-weight: 700;
    font-size: {T_BODY}px;
}}
QWidget#brandBox {{
    border-bottom: 1px solid {BORDER};
}}
QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:horizontal {{
    width: 10px;
}}
QSplitter::handle:vertical {{
    height: 10px;
}}
QMessageBox {{
    background: {PANEL};
}}
QScrollBar:vertical {{
    background: {BG};
    width: 8px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {_mix(BORDER, ACCENT, 0.35)};
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: {BG};
    height: 8px;
}}
QScrollBar::handle:horizontal {{
    background: {_mix(BORDER, ACCENT, 0.35)};
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {ACCENT};
}}
QLabel#hudIndex {{
    font-family: {FONT_MONO};
    font-size: {T_SMALL}px;
    font-weight: 600;
    color: {TEXT_DIM};
}}
QLabel#hudTag {{
    font-family: {FONT_MONO};
    font-size: {T_CAPTION}px;
    color: {TEXT_DIM};
}}
QPushButton[ghost="true"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {RADIUS_MD}px;
    padding: {SPACING_SM}px {SPACING_LG}px;
    color: {TEXT_DIM};
}}
QPushButton[ghost="true"]:hover {{
    background: {PANEL_ALT};
    color: {TEXT};
    border-color: {BORDER};
}}
QPushButton[ghost="true"]:disabled {{
    color: {TEXT_DIM};
    background: transparent;
    border-color: transparent;
}}
"""
    # Every font size in the stylesheet comes from the type scale above, so
    # no extra scaling pass is needed here.
    return qss



def apply(app) -> None:
    from PySide6.QtGui import QColor, QPalette

    if app.style() is None or app.style().objectName() != "Fusion":
        app.setStyle("Fusion")
    load_fonts()
    # Apply global font settings
    _set_global_fonts()
    qss = build_stylesheet()
    if app.styleSheet() != qss:
        app.setStyleSheet(qss)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(PANEL))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(PANEL_ALT))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(PANEL))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(PANEL_ALT))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_DIM))
    app.setPalette(palette)


def set_application_fonts() -> None:
    """Initialize application-wide font settings.

    This function should be called early in application startup to ensure
    consistent font rendering across different platforms and systems.
    """
    _set_global_fonts()
