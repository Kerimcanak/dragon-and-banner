# Pygame UI Controller: Screens, KOEI-style 3D Beveled Panels, Modals, and Windowed/Fullscreen Display
import math
from typing import Any, Callable, Dict, List, Optional, Tuple

import pygame

from .audio import AMBIENCE, BGM, SFX
from .battle import NorthSouthBattle
from .data import SEASONS, TERRAIN, TROOPS
from .engine import GameEngine, total_troops
from .fx import FX_RNG, RUMORS, SEASON_FLAVOR, WEATHER_LABELS, roll_weather
from .raid import NorthSouthRaid
from .renderer import ASSETS, MapRenderer, draw_event_art, draw_star, draw_title_backdrop

LOGICAL_W = 1280
LOGICAL_H = 760

# Retro 16-bit KOEI color palette
C_BG_DEEP = (22, 42, 74)
C_PANEL_TOP = (38, 69, 122)
C_PANEL_BOT = (22, 43, 80)
C_PANEL_INNER = (21, 40, 71)
C_BORDER_LIGHT = (247, 216, 139)
C_BORDER_DARK = (140, 99, 32)
C_BORDER_OUTER = (9, 19, 38)
C_TEXT_MAIN = (241, 237, 224)
C_TEXT_MUTED = (154, 167, 189)
C_GOLD = (230, 186, 92)
C_MING = (200, 62, 55)
C_QING = (204, 156, 36)
C_REBEL = (124, 132, 140)
C_GOOD = (82, 196, 123)
C_WARN = (229, 169, 60)
C_DANGER = (224, 86, 86)


def point_in_poly(x: float, y: float, poly: List[List[int]]) -> bool:
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        intersect = (yi > y) != (yj > y) and x < ((xj - xi) * (y - yi)) / (yj - yi + 0.0001) + xi
        if intersect:
            inside = not inside
        j = i
    return inside


def wrap_text(text: str, font: pygame.font.Font, max_w: int) -> List[str]:
    words = text.split(" ")
    lines: List[str] = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        if font.size(test)[0] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def blit_aspect_fit(surface: pygame.Surface, img: pygame.Surface, rect: pygame.Rect) -> None:
    iw, ih = img.get_size()
    if iw <= 0 or ih <= 0:
        return
    scale = min(rect.w / iw, rect.h / ih)
    nw = max(1, int(round(iw * scale)))
    nh = max(1, int(round(ih * scale)))
    scaled = pygame.transform.smoothscale(img, (nw, nh))
    surface.blit(scaled, (rect.centerx - nw // 2, rect.centery - nh // 2))


def draw_koei_box(surface: pygame.Surface, rect: pygame.Rect, bg=C_PANEL_BOT) -> None:
    pygame.draw.rect(surface, bg, rect)
    pygame.draw.rect(surface, C_BORDER_OUTER, rect.inflate(4, 4), 2)
    pygame.draw.line(surface, C_BORDER_LIGHT, rect.topleft, rect.topright, 3)
    pygame.draw.line(surface, C_BORDER_LIGHT, rect.topleft, rect.bottomleft, 3)
    pygame.draw.line(surface, C_BORDER_DARK, rect.bottomleft, rect.bottomright, 3)
    pygame.draw.line(surface, C_BORDER_DARK, rect.topright, rect.bottomright, 3)


def draw_retro_btn(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    font: pygame.font.Font,
    mouse_pos: Tuple[int, int],
    primary: bool = False,
    disabled: bool = False,
    active: bool = False,
    sublabel: Optional[str] = None,
) -> None:
    hovered = rect.collidepoint(mouse_pos) and not disabled
    if primary:
        bg = (196, 133, 29) if hovered else (168, 113, 24)
        top_c = (255, 227, 153)
        bot_c = (84, 52, 5)
        txt_c = (255, 246, 220)
    elif active:
        bg = (58, 95, 160)
        top_c = C_BORDER_LIGHT
        bot_c = (12, 26, 51)
        txt_c = (255, 232, 163)
    else:
        bg = (50, 79, 135) if hovered else (37, 59, 102)
        top_c = C_BORDER_LIGHT if hovered else (127, 164, 217)
        bot_c = (12, 26, 51)
        txt_c = C_TEXT_MAIN

    if disabled:
        bg = (26, 40, 66)
        top_c = (70, 85, 110)
        txt_c = (110, 120, 138)

    pygame.draw.rect(surface, (9, 19, 38), rect.move(2, 2))
    pygame.draw.rect(surface, bg, rect)
    pygame.draw.line(surface, top_c, rect.topleft, rect.topright, 2)
    pygame.draw.line(surface, top_c, rect.topleft, rect.bottomleft, 2)
    pygame.draw.line(surface, bot_c, rect.bottomleft, rect.bottomright, 2)
    pygame.draw.line(surface, bot_c, rect.topright, rect.bottomright, 2)

    prev_clip = surface.get_clip()
    surface.set_clip(rect.inflate(-6, -4))
    if sublabel:
        s1 = font.render(label, True, txt_c)
        s2 = font.render(sublabel, True, C_GOLD if not disabled else txt_c)
        surface.blit(s1, (rect.centerx - s1.get_width() // 2, rect.centery - s1.get_height() + 1))
        surface.blit(s2, (rect.centerx - s2.get_width() // 2, rect.centery + 1))
    else:
        s1 = font.render(label, True, txt_c)
        surface.blit(s1, (rect.centerx - s1.get_width() // 2, rect.centery - s1.get_height() // 2))
    surface.set_clip(prev_clip)


MING_PLAYLIST = [
    "gaoshan_liushui",
    "kyu_ren_kan",
    "yue_er_ming",
    "embroidered_silk",
    "haha_diao",
    "qiao_qinglang",
    "china_heroically",
]
QING_PLAYLIST = [
    "jiangjun_ling",
    "oroqen_song",
    "uyuudai",
    "dagula",
    "sen_ji_de_ma",
    "gadamerin",
    "alamuhan",
    "san_da_ji_lu",
]
TRACK_TITLES = {
    "gaoshan_liushui": "High Mountains & Flowing Water",
    "kyu_ren_kan": "Kyu Ren Kan (Chinese Spring)",
    "yue_er_ming": "Bright Moon (Erhu)",
    "embroidered_silk": "Embroidered Silk Skirt (Erhu)",
    "haha_diao": "Haha Diao (Erhu)",
    "qiao_qinglang": "Qiao Qinglang",
    "china_heroically": "China Heroically",
    "jiangjun_ling": "General's Command",
    "oroqen_song": "Oroqen Song (Erhu)",
    "uyuudai": "Uyuudai (Steppe Spring)",
    "dagula": "Dagula",
    "sen_ji_de_ma": "Senjidema",
    "gadamerin": "Gada Meilin",
    "alamuhan": "Alamuhan",
    "san_da_ji_lu": "Three Rules & Eight Notices",
}


class DragonBannerApp:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Dragon & Banner: Ming-Qing Transition (1636)")

        self.fullscreen = False
        self.screen = pygame.display.set_mode((LOGICAL_W, LOGICAL_H), pygame.RESIZABLE)
        self.virtual = pygame.Surface((LOGICAL_W, LOGICAL_H))
        self.map_surface = pygame.Surface((900, 580))
        self.battle_surface = pygame.Surface((680, 260))
        self.event_art_surface = pygame.Surface((360, 120))

        self.clock = pygame.time.Clock()
        self.running = True
        self.crt_on = True

        self.engine = GameEngine()
        self.map_renderer = MapRenderer()
        self.ns_battle = NorthSouthBattle(self.engine)
        self.ns_raid = NorthSouthRaid()

        self.screen_mode = "splash"  # splash, title, game
        self.modal_mode: Optional[str] = None  # battle, raid, event, help, gameover

        # Fonts
        self.f_title = pygame.font.SysFont("couriernew,consolas,monospace", 34, bold=True)
        self.f_h2 = pygame.font.SysFont("couriernew,consolas,monospace", 18, bold=True)
        self.f_h3 = pygame.font.SysFont("couriernew,consolas,monospace", 14, bold=True)
        self.f_md = pygame.font.SysFont("couriernew,consolas,monospace", 13, bold=True)
        self.f_sm = pygame.font.SysFont("couriernew,consolas,monospace", 12, bold=False)
        self.f_sm_b = pygame.font.SysFont("couriernew,consolas,monospace", 12, bold=True)
        self.f_xs = pygame.font.SysFont("couriernew,consolas,monospace", 11, bold=True)

        # Advisor state
        self.advisor_emotion = "determined"
        self.advisor_text = "Ready for your orders, my Lord."

        # Banner state
        self.banner_text = ""
        self.banner_until = 0

        # AI turn sequential playback
        self.ai_turn_busy = False
        self.ai_steps_queue: List[Dict[str, Any]] = []
        self.ai_next_step_at = 0
        self.ai_pending_battles: List[Dict[str, Any]] = []

        # Battle/Raid modal state
        self.battle_queue: List[Dict[str, Any]] = []
        self.on_battle_queue_done: Optional[Callable] = None
        self.last_battle_report: Optional[Dict[str, Any]] = None
        self.current_pending: Optional[Dict[str, Any]] = None
        self.battle_finished = False
        self.battle_hud_snap: Dict[str, Any] = {}
        self.battle_log_lines: List[Tuple[str, Tuple[int, int, int]]] = []

        # Event modal state
        self.current_event: Optional[Dict[str, Any]] = None
        self.on_event_done: Optional[Callable] = None

        # Save / Load modal state
        self.save_slots_cache: List[Dict[str, Any]] = []
        self.load_return_screen: str = "title"
        self.saveload_return_modal: Optional[str] = None

        # March sliders state
        self.send_vals = {"inf": 0, "arc": 0, "cav": 0}
        self.dragging_slider: Optional[str] = None

        # Clickable regions rebuilt each frame
        self.buttons: List[Tuple[pygame.Rect, Callable]] = []
        self.slider_rects: Dict[str, Tuple[pygame.Rect, int]] = {}
        self.advisor_rect = pygame.Rect(0, 0, 0, 0)
        self.map_rect = pygame.Rect(16, 66, 900, 580)
        self.battle_canvas_rect = pygame.Rect(0, 0, 680, 260)

        # Prebuild CRT scanline overlay & shared small UI overlays
        self.crt_overlay = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        for y in range(0, LOGICAL_H, 3):
            pygame.draw.line(self.crt_overlay, (0, 0, 0, 34), (0, y), (LOGICAL_W, y), 1)
        self._leg_bg = pygame.Surface((460, 22), pygame.SRCALPHA)
        self._leg_bg.fill((9, 19, 38, 210))
        self._rumor_bar = pygame.Surface((410, 22), pygame.SRCALPHA)

        # Liveliness & ambient visual/audio state
        self.weather = "clear"
        self.last_season_key: Optional[Tuple[int, int, int]] = None
        self.season_card_until = 0
        self.season_card_text: Tuple[str, str] = ("", "")
        self.displayed_gold: Optional[float] = None
        self.gold_flash_until = 0
        self.gold_flash_col = C_GOOD
        self.last_advisor_change = pygame.time.get_ticks()
        self.next_chatter_ms = FX_RNG.uniform(30000.0, 50000.0)
        self.rumor_text = FX_RNG.choice(RUMORS)
        self.rumor_x = 410.0
        self.last_hover_key: Optional[Tuple[int, int, int, int]] = None
        self.frame_tick = 0
        self.last_frame_ms = pygame.time.get_ticks()
        self._last_dt_ms = 16.0

    def toggle_fullscreen(self) -> None:
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode((LOGICAL_W, LOGICAL_H), pygame.RESIZABLE)

    def _display_transform(self) -> Tuple[float, int, int, int, int]:
        sw, sh = self.screen.get_size()
        scale = min(sw / LOGICAL_W, sh / LOGICAL_H)
        dw = int(LOGICAL_W * scale)
        dh = int(LOGICAL_H * scale)
        ox = (sw - dw) // 2
        oy = (sh - dh) // 2
        return scale, ox, oy, dw, dh

    def window_to_virtual(self, pos: Tuple[int, int]) -> Tuple[int, int]:
        scale, ox, oy, _, _ = self._display_transform()
        vx = int((pos[0] - ox) / max(0.01, scale))
        vy = int((pos[1] - oy) / max(0.01, scale))
        return max(0, min(LOGICAL_W - 1, vx)), max(0, min(LOGICAL_H - 1, vy))

    def show_banner(self, msg: str, duration_ms: int = 2400) -> None:
        self.banner_text = msg
        self.banner_until = pygame.time.get_ticks() + duration_ms

    def set_advisor(self, emotion: str, text: str) -> None:
        self.advisor_emotion = emotion or "happy"
        self.advisor_text = text
        self.last_advisor_change = pygame.time.get_ticks()

    def _is_wild_manchu(self, prov_or_type: Any) -> bool:
        return prov_or_type == "wild_manchu" or (
            isinstance(prov_or_type, dict)
            and (
                prov_or_type.get("id") == "mukden"
                or prov_or_type.get("rebelType") == "wild_manchu"
                or prov_or_type.get("targetId") == "mukden"
            )
        )

    def get_faction_label(self, faction: str, prov_or_type: Any = None) -> str:
        if faction != "rebel":
            return faction.upper()
        is_mongol = prov_or_type == "mongol" or (
            isinstance(prov_or_type, dict)
            and (
                prov_or_type.get("id") == "chahar"
                or prov_or_type.get("rebelType") == "mongol"
                or prov_or_type.get("targetId") == "chahar"
            )
        )
        if is_mongol:
            return "MONGOLIAN TRIBES"
        if self._is_wild_manchu(prov_or_type):
            return "WILD MANCHU TRIBES"
        return "REBELS"

    def get_flag_key(self, owner: str, prov_or_type: Any = None) -> str:
        if owner == "qing":
            return "qing"
        if owner == "ming":
            return "ming"
        is_mongol = prov_or_type == "mongol" or (
            isinstance(prov_or_type, dict)
            and (
                prov_or_type.get("id") == "chahar"
                or prov_or_type.get("rebelType") == "mongol"
                or prov_or_type.get("targetId") == "chahar"
            )
        )
        if is_mongol:
            return "mongol"
        if self._is_wild_manchu(prov_or_type):
            return "manchu_rebel"
        return "rebel"

    def get_situational_advice(self, st: Dict[str, Any]) -> Tuple[str, str]:
        fac = st["playerFaction"]
        my_provs = self.engine.get_faction_provinces(fac)
        cap = st["provinces"].get(st["capitals"][fac])
        pool = []

        if cap and total_troops(cap["troops"]) < 25:
            pool.extend([
                ("shocked", f"{cap['name']} is dangerously exposed! Keep at least 25 troops guarding our capital."),
                ("angry", f"An empty {cap['name']} invites disaster, my Lord—recruit Infantry there!"),
            ])
        if st["gold"][fac] < 45:
            pool.extend([
                ("confused", "The treasury runs thin! Launch a Caravan Raid or Loot Village to fund our armies."),
                ("wink", "Short on silver? A swift raid on a neighbor's supply caravan pays well!"),
            ])
        unrest_prov = next((p for p in my_provs if p["unrest"] >= 35), None)
        if unrest_prov:
            pool.extend([
                ("angry", f"{unrest_prov['name']} is seething at {unrest_prov['unrest']}% unrest! Pacify it before rebels rise."),
                ("crying", f"Peasants in {unrest_prov['name']} are restless ({unrest_prov['unrest']}%)—spend 45g to restore order!"),
            ])
        damaged = next((p for p in my_provs if p["maxWall"] > 0 and p["wall"] < p["maxWall"] * 0.55), None)
        if damaged:
            pool.append(("shocked", f"The walls of {damaged['name']} are battered ({damaged['wall']}/{damaged['maxWall']})! Repair them to hold off sieges."))
        if self.engine.get_faction_provinces("rebel"):
            pool.append(("confused", "Grey rebel tiles cut neighboring tax income by 20% and slow battles. Clear them when ready!"))
        if st.get("qingRelocated"):
            pool.append((
                "determined" if fac == "qing" else "excited",
                "Mukden has fallen, yet Beijing stands! Rally the Eight Banners here!"
                if fac == "qing"
                else "Mukden has fallen, yet Qing holds Beijing! Strike the capital!",
            ))
        if st["mingRelocated"]:
            pool.append((
                "excited" if fac == "qing" else "determined",
                "Beijing is ours! Now press south across the Yangtze to take Nanjing!"
                if fac == "qing"
                else "Beijing has fallen, yet Nanjing stands! Hold the Yangtze river crossings!",
            ))
        strong_front = next(
            (p for p in my_provs if total_troops(p["troops"]) >= 120 and any(st["provinces"][n]["owner"] != fac for n in p["neighbors"])),
            None,
        )
        if strong_front:
            pool.append(("excited", f"Our host at {strong_front['name']} ({total_troops(strong_front['troops'])} troops) is ready to strike!"))

        pool.extend([
            ("determined", "Infantry counters Cavalry, Cavalry flanks Archers, and Archers shred Infantry on walls!"),
            ("wink", "Cavalry excels on open Plains and Steppes, but struggles storming stone city walls."),
            ("happy", "Remember: fortified cities resist with their Siege Layer even if 0 troops guard them!"),
            (
                "confused",
                "Ming armies cannot maneuver across the open steppe—pushing into Chahar clears Qing, leaving it to local Mongolian Tribes!"
                if fac == "ming"
                else "Use our Eight Banners Cavalry to raid Ming supply caravans before big sieges!",
            ),
            ("determined", "Watch Logistics Attrition: marching more than 190 troops inland (or 170 north of the Wall) strains supply lines!"),
            ("wink", "Never leave your capital empty—below 20 troops in Beijing invites Li Zicheng's riots!"),
            ("happy", "Repairing walls and pacifying unrest for 45g prevents costly peasant rebellions."),
            ("excited", "In tactical battles, toggle AUTO-PLAY OFF and use WASD + Spacebar to lead charges yourself!"),
            ("determined", "River crossings like Nanjing and Wuchang bottleneck armies onto narrow wooden bridges—use Archers there!"),
            ("confused", "Mountain passes like Datong and Taiyuan blunt Cavalry charges; send Infantry to hold the high ground."),
            ("wink", "Low on gold? A swift Loot Village raid can net 40g+ while stirring unrest in enemy lands."),
            ("happy", "Rebels can defect back to Ming or Qing over time—especially if their neighbors stay strong and orderly."),
            (
                "excited",
                "Hong Taiji's Eight Banners thrive on momentum—strike Shanhai Pass before Ming walls are fully repaired!"
                if fac == "qing"
                else "Shanhai Pass and Ningyuan are the shield of the north. Keep their walls strong and garrisons well-stocked!",
            ),
            (
                "determined",
                "Beyond 1641, peasant uprisings intensify in Xi'an—watch for Ming's western flank to crack!"
                if fac == "qing"
                else "Xi'an and Kaifeng are prone to famine and unrest—keep a close eye on the western heartland!",
            ),
            (
                "wink",
                "By 1644, General Wu Sangui may open Shanhai Pass if the Ming court falters—keep gold ready for diplomacy!"
                if fac == "qing"
                else "By 1644, keep 50g in reserve to pay Wu Sangui's Guan-Ning veterans at Shanhai Pass!",
            ),
        ])
        return FX_RNG.choice(pool)

    def open_load_modal(self, return_modal: Optional[str] = None) -> None:
        SFX.click()
        self.save_slots_cache = self.engine.list_save_slots()
        self.saveload_return_modal = return_modal
        self.modal_mode = "load"

    def open_save_modal(self, return_modal: Optional[str] = None) -> None:
        SFX.click()
        self.save_slots_cache = self.engine.list_save_slots()
        self.saveload_return_modal = return_modal
        self.modal_mode = "save"

    def handle_save_slot(self, slot_id: str) -> None:
        res = self.engine.save_to_slot(slot_id)
        if res["ok"]:
            SFX.fortify()
            self.save_slots_cache = self.engine.list_save_slots()
            self.show_banner("Campaign saved!", 2000)
            self.modal_mode = None
        else:
            self.show_banner(res.get("msg", "Save failed!"), 2400)

    def play_map_music(self, faction: str) -> None:
        playlist = QING_PLAYLIST if faction == "qing" else MING_PLAYLIST
        BGM.play_playlist(playlist, shuffle_start=True)

    def next_bgm_track(self) -> None:
        SFX.click()
        trk = BGM.next_track()
        if trk:
            self.show_banner(f"BGM: {TRACK_TITLES.get(trk, trk)}", 2000)

    def handle_load_slot(self, slot_id: str) -> None:
        res = self.engine.load_from_slot(slot_id)
        if not res["ok"]:
            self.show_banner(res.get("msg", "Load failed!"), 2400)
            return
        SFX.gong()
        st = self.engine.get_state()
        assert st is not None
        self.ai_turn_busy = False
        self.ai_steps_queue = []
        self.ai_pending_battles = []
        self.battle_queue = []
        self.modal_mode = None
        self.screen_mode = "game"
        self.displayed_gold = None
        self.last_season_key = None
        self.play_map_music(st["playerFaction"])
        self.set_advisor("happy", f"Campaign resumed at {SEASONS[st['seasonIdx']]} {st['year']}, my Lord.")
        self.show_banner("Campaign loaded!", 2000)
        self.check_game_over()

    def quit_to_title(self) -> None:
        SFX.click()
        self.ai_turn_busy = False
        self.ai_steps_queue = []
        self.ai_pending_battles = []
        self.battle_queue = []
        self.modal_mode = None
        self.screen_mode = "title"
        BGM.play("title_theme")

    def quit_game(self) -> None:
        SFX.click()
        self.running = False

    def start_campaign(self, faction: str) -> None:
        SFX.gong()
        self.engine.init_game(faction)
        self.play_map_music(faction)
        self.screen_mode = "game"
        self.modal_mode = None
        self.displayed_gold = None
        self.last_season_key = None
        self.set_advisor(
            "determined",
            "The Eight Banners stand ready at Mukden! Let us breach the Pass."
            if faction == "qing"
            else "Guard Beijing and keep the provinces pacified, my Lord!",
        )

    def get_valid_map_targets(self, st: Dict[str, Any], sel: Optional[Dict[str, Any]]) -> List[str]:
        if not st or not st["marchMode"] or not sel:
            return []
        if st["raidModeType"]:
            return [nid for nid in sel["neighbors"] if st["provinces"][nid]["owner"] != st["playerFaction"]]
        return list(sel["neighbors"])

    def handle_recruit(self, t_type: str) -> None:
        if self.ai_turn_busy:
            return
        st = self.engine.get_state()
        assert st is not None
        res = self.engine.recruit(st["selectedId"], t_type)
        if not res["ok"]:
            self.show_banner(res["msg"])
            return
        SFX.recruit()
        p = st["provinces"][st["selectedId"]]
        self.map_renderer.add_map_popup(p["x"], p["y"] - 34, f"+25 {t_type.upper()}", (123, 227, 158))
        self.set_advisor("happy", f"Fresh {TROOPS[t_type]['name']} mustered at {p['name']}!")

    def handle_fortify(self) -> None:
        if self.ai_turn_busy:
            return
        st = self.engine.get_state()
        assert st is not None
        res = self.engine.fortify_and_pacify(st["selectedId"])
        if not res["ok"]:
            self.show_banner(res["msg"])
            return
        SFX.fortify()
        p = st["provinces"][st["selectedId"]]
        self.map_renderer.add_map_popup(p["x"], p["y"] - 34, "FORTIFIED!", (255, 232, 163))
        self.set_advisor("wink", f"Walls mended and order restored in {p['name']}!")

    def handle_start_march(self) -> None:
        if self.ai_turn_busy:
            return
        st = self.engine.get_state()
        assert st is not None
        p = st["provinces"][st["selectedId"]]
        if total_troops(p["troops"]) <= 0:
            self.show_banner("No troops in this province to march!")
            return
        SFX.click()
        st["marchMode"] = True
        st["raidModeType"] = None
        for k in ("inf", "arc", "cav"):
            mx = p["troops"][k]
            self.send_vals[k] = min(mx, math.ceil(mx * 0.7 / 5) * 5)

    def start_raid_picker(self, raid_type: str) -> None:
        if self.ai_turn_busy:
            return
        st = self.engine.get_state()
        assert st is not None
        p = st["provinces"][st["selectedId"]]
        if total_troops(p["troops"]) < 15:
            self.show_banner("Need at least 15 troops to launch a raid!")
            return
        enemy_nbs = [nid for nid in p["neighbors"] if st["provinces"][nid]["owner"] != st["playerFaction"]]
        if not enemy_nbs:
            self.show_banner("No adjacent enemy/rebel provinces to raid!")
            return
        SFX.click()
        if len(enemy_nbs) == 1:
            self.execute_raid_to(enemy_nbs[0], raid_type)
            return
        st["marchMode"] = True
        st["raidModeType"] = raid_type

    def execute_raid_to(self, target_id: str, raid_type: str) -> None:
        if self.ai_turn_busy:
            return
        st = self.engine.get_state()
        assert st is not None
        res = self.engine.launch_raid(st["selectedId"], target_id, raid_type)
        if not res["ok"]:
            self.show_banner(res["msg"])
            return
        st["marchMode"] = False
        st["raidModeType"] = None
        SFX.march()
        self.flush_recent_marches(st)
        origin_p = st["provinces"][st["selectedId"]]
        target_p = st["provinces"][target_id]
        self.map_renderer.add_map_march(origin_p, target_p, st["playerFaction"])
        self.map_renderer.add_map_flame(target_p)
        self.play_battle_queue([res["pendingRaid"]], lambda _r: self.check_game_over())

    def execute_march_to(self, target_id: str) -> None:
        if self.ai_turn_busy:
            return
        st = self.engine.get_state()
        assert st is not None
        sent = dict(self.send_vals)
        if total_troops(sent) <= 0:
            self.show_banner("Select at least some troops to send!")
            return
        res = self.engine.march_or_attack(st["selectedId"], target_id, sent, st["playerFaction"], True)
        if not res["ok"]:
            self.show_banner(res["msg"])
            return
        st["marchMode"] = False
        SFX.march()
        self.flush_recent_marches(st)
        if res.get("pendingBattle"):
            def on_done(last_report):
                if last_report and last_report.get("attackerWon") and last_report.get("targetId") != "chahar":
                    st["selectedId"] = target_id
                self.show_next_event_popup(self.check_game_over)
            self.play_battle_queue([res["pendingBattle"]], on_done)
        else:
            st["selectedId"] = target_id

    def flush_recent_marches(self, st: Dict[str, Any]) -> None:
        while st["recentMarches"]:
            m = st["recentMarches"].pop(0)
            fp = st["provinces"].get(m["fromId"])
            tp = st["provinces"].get(m["toId"])
            self.map_renderer.add_map_arrow(fp, tp, m["faction"])
            self.map_renderer.add_map_march(fp, tp, m["faction"])
            if tp and tp["owner"] != m["faction"]:
                self.map_renderer.add_map_flame(tp)

    def handle_end_turn(self) -> None:
        st = self.engine.get_state()
        if not st or st["gameOver"] or self.ai_turn_busy:
            return
        self.ai_turn_busy = True
        st["marchMode"] = False
        st["raidModeType"] = None
        SFX.turn_chime(st["seasonIdx"])
        ai_label = "QING COURT ACTING..." if st["aiFaction"] == "qing" else "MING COURT ACTING..."
        self.show_banner(ai_label, 1200)
        self.set_advisor("confused", f"{st['aiFaction'].upper()} banners are on the move! Watch our borders...")

        battles = self.engine.end_turn()
        st["recentMarches"] = []
        actions = list(st["aiActions"])
        st["aiActions"] = []
        self.ai_pending_battles = [
            b for b in battles if b["atkFaction"] == st["playerFaction"] or b["defFaction"] == st["playerFaction"]
        ]
        self.ai_steps_queue = actions
        self.ai_next_step_at = pygame.time.get_ticks() + (700 if not actions else 500)

    def update_ai_playback(self) -> None:
        if not self.ai_turn_busy:
            return
        now = pygame.time.get_ticks()
        if now < self.ai_next_step_at:
            return
        st = self.engine.get_state()
        assert st is not None

        if self.ai_steps_queue:
            act = self.ai_steps_queue.pop(0)
            if act["type"] == "recruit":
                p = st["provinces"].get(act["provId"])
                SFX.recruit()
                if p:
                    pcol = (255, 224, 112) if act.get("faction") == "qing" else (255, 132, 125)
                    self.map_renderer.add_map_popup(p["x"], p["y"] - 34, act["label"], pcol)
                self.show_banner(act["desc"], 900)
            elif act["type"] == "fortify":
                p = st["provinces"].get(act["provId"])
                SFX.fortify()
                if p:
                    self.map_renderer.add_map_popup(p["x"], p["y"] - 34, act["label"], (255, 232, 163))
                self.show_banner(act["desc"], 900)
            elif act["type"] in ("march", "raid"):
                fp = st["provinces"].get(act["fromId"])
                tp = st["provinces"].get(act["toId"])
                if act["type"] == "raid":
                    SFX.raid_tune()
                else:
                    SFX.march()
                self.map_renderer.add_map_arrow(fp, tp, act["faction"])
                self.map_renderer.add_map_march(fp, tp, act["faction"])
                if (act.get("isAttack") or act["type"] == "raid") and tp:
                    self.map_renderer.add_map_flame(tp)
                if act.get("desc"):
                    self.show_banner(act["desc"], 900)
                elif fp and tp:
                    self.show_banner(f"{act['faction'].upper()} {'attacks' if act.get('isAttack') else 'marches'} {fp['name']} -> {tp['name']}", 900)
            self.ai_next_step_at = now + (720 if self.ai_steps_queue else 550)
            return

        # Done playing AI steps
        self.ai_turn_busy = False
        if self.ai_pending_battles:
            pb = self.ai_pending_battles
            self.ai_pending_battles = []
            self.play_battle_queue(pb, lambda _r: self.show_next_event_popup(self.check_game_over))
        else:
            if st["logs"] and st["logs"][0]["type"] == "rebel":
                SFX.rebel_alarm()
                self.set_advisor("angry", "Rebels and bandits stir across the realm! Watch our unrest!")
            elif st["gold"][st["playerFaction"]] < 40:
                self.set_advisor("confused", "Our treasury runs thin, my Lord. Perhaps a raid or tax decree?")
            else:
                self.set_advisor("happy", f"A new season dawns ({SEASONS[st['seasonIdx']]} {st['year']}). Our coffers are replenished.")
            self.show_next_event_popup(self.check_game_over)

    def play_battle_queue(self, queue: List[Dict[str, Any]], on_done: Optional[Callable] = None) -> None:
        self.battle_queue = list(queue)
        self.on_battle_queue_done = on_done
        self.last_battle_report = None
        self.play_next_battle()

    def play_next_battle(self) -> None:
        st = self.engine.get_state()
        if st and st["gameOver"]:
            self.battle_queue = []
        if not self.battle_queue:
            self.modal_mode = None
            if st and not st["gameOver"]:
                self.play_map_music(st["playerFaction"])
            if self.on_battle_queue_done:
                cb = self.on_battle_queue_done
                self.on_battle_queue_done = None
                cb(self.last_battle_report)
            return

        pending = self.battle_queue.pop(0)
        self.current_pending = pending
        self.battle_finished = False
        self.battle_log_lines = []
        st = self.engine.get_state()
        assert st is not None

        if pending.get("kind") == "raid":
            self.modal_mode = "raid"
            SFX.raid_tune()
            BGM.play(FX_RNG.choice(["raid_procedural", "alamuhan", "oroqen_song"]))
            is_caravan = pending["raidType"] == "caravan"
            v_name = pending.get("villageName") or f"{pending['targetName']} Village"
            intro = (
                f"Supply Caravan Raid at {pending['targetName']}! Raiders auto-advance to plunder gold."
                if is_caravan
                else f"Looting {v_name} ({pending['targetName']})! Forces advance against local militia."
            )
            self.battle_log_lines.append((intro, C_TEXT_MAIN))

            def on_hud(snap):
                self.battle_hud_snap = snap

            def on_fin(report):
                self.engine.apply_raid_outcome(report)
                self.battle_finished = True
                self.battle_hud_snap["loot"] = report["loot"]
                self.battle_hud_snap["wagonsLeft"] = 0
                res_txt = (
                    f"RESULT: PLUNDERED {report['loot']}g AT {report['targetName'].upper()}!"
                    if report["success"]
                    else f"RESULT: RAID REPELLED AT {report['targetName'].upper()}!"
                )
                self.battle_log_lines.append((res_txt, (123, 227, 158) if report["success"] else (255, 142, 122)))
                player_won = (report["atkFaction"] == st["playerFaction"]) if report["success"] else (report["defFaction"] == st["playerFaction"])
                if player_won:
                    SFX.loot()
                    self.set_advisor(
                        "wink",
                        f"Plundered {report['loot']}g at {report['targetName']}! That will fund our armies."
                        if report["atkFaction"] == st["playerFaction"]
                        else f"Our defenders at {report['targetName']} drove off the {report['atkFaction'].upper()} raiders!",
                    )
                else:
                    SFX.clash()
                    self.set_advisor(
                        "shocked",
                        f"Our raiders met fierce resistance at {report['targetName']}!"
                        if report["atkFaction"] == st["playerFaction"]
                        else f"{report['targetName']} was plundered for {report['loot']}g by {report['atkFaction'].upper()}!",
                    )

            self.ns_raid.start(pending, on_hud, on_fin)
            return

        # Tactical Battle
        self.modal_mode = "battle"
        is_initial_siege = total_troops(pending["defArmy"]) == 0 and pending["wall"] > 0
        SFX.battle_fanfare(is_initial_siege)
        BGM.play("ambush_rock" if is_initial_siege else FX_RNG.choice(["shimian_maifu", "gadamerin"]))
        self.battle_log_lines.append((
            f"Tactical AI Battle at {pending['targetName']}! Toggle AUTO-PLAY OFF for manual control, or FAST RESOLVE to skip.",
            C_TEXT_MAIN,
        ))

        def on_bhud(snap):
            self.battle_hud_snap = snap
            if snap.get("siegeActive") and BGM.get_current_track() != "ambush_rock":
                BGM.play("ambush_rock")

        def on_bfin(report):
            self.last_battle_report = report
            self.engine.apply_battle_outcome(report)
            target_p = self.engine.get_state()["provinces"].get(report["targetId"])
            if target_p:
                self.map_renderer.add_map_flame(target_p)
                if report.get("attackerWon"):
                    SFX.capture_sting()
                    self.map_renderer.add_map_popup(target_p["x"], target_p["y"] - 42, "CAPTURED!", (255, 216, 77))
            if report.get("followUpBattle"):
                self.battle_queue.insert(0, report["followUpBattle"])
            self.battle_finished = True
            self.battle_hud_snap = {
                "atk": report["atkEnd"],
                "def": report["defEnd"],
                "wall": report["wallEnd"],
                "maxWall": report["maxWall"],
                "selectedType": self.battle_hud_snap.get("selectedType", "inf"),
                "siegeActive": report.get("siegeTriggered", False),
                "autoPlay": self.battle_hud_snap.get("autoPlay", True),
            }
            atk_lbl = self.get_faction_label(report["atkFaction"], report)
            def_lbl = self.get_faction_label(report["defFaction"], report)
            res_txt = (
                f"RESULT: {atk_lbl} CAPTURED {report['targetName'].upper()}!"
                if report["attackerWon"]
                else f"RESULT: {def_lbl} DEFENDED {report['targetName'].upper()}!"
            )
            self.battle_log_lines.append((res_txt, (123, 227, 158) if report["attackerWon"] else (255, 142, 122)))
            player_won = (report["atkFaction"] == st["playerFaction"]) if report["attackerWon"] else (report["defFaction"] == st["playerFaction"])
            if player_won:
                SFX.victory()
                self.set_advisor(
                    "excited",
                    f"Glorious victory at {report['targetName']}! Our banners fly high!"
                    if report["atkFaction"] == st["playerFaction"]
                    else f"{report['targetName']} held! We crushed the {report['atkFaction'].upper()} assault!",
                )
            else:
                SFX.clash()
                self.set_advisor(
                    "crying",
                    f"Our forces were repelled at {report['targetName']}... We must regroup!"
                    if report["atkFaction"] == st["playerFaction"]
                    else f"{report['targetName']} has fallen to {report['atkFaction'].upper()}!",
                )

        self.ns_battle.start(pending, st["playerFaction"], on_bhud, on_bfin)

    def show_next_event_popup(self, on_done: Optional[Callable] = None) -> None:
        if on_done is not None:
            self.on_event_done = on_done
        ev = self.engine.pop_pending_event()
        if not ev:
            self.modal_mode = None
            if self.on_event_done:
                cb = self.on_event_done
                self.on_event_done = None
                cb()
            return
        self.current_event = ev
        self.modal_mode = "event"
        draw_event_art(self.event_art_surface, ev.get("art", "edict"))
        if ev.get("tagType") in ("bad", "rebel"):
            SFX.event_bad()
        else:
            SFX.event_good()

    def check_game_over(self) -> None:
        st = self.engine.get_state()
        if not st or not st["gameOver"]:
            return
        self.modal_mode = "gameover"
        player_won = st["gameOver"]["winner"] == st["playerFaction"]
        if player_won:
            BGM.play("mo_li_hua")
            SFX.victory()
        else:
            BGM.stop()
            SFX.defeat()

    # Main loop
    def run(self) -> None:
        while self.running:
            self.handle_events()
            self.update()
            self.render()
            self.clock.tick(60)
        pygame.quit()

    def handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11 or (event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)):
                    self.toggle_fullscreen()
                elif event.key == pygame.K_ESCAPE:
                    if self.modal_mode in ("save", "load"):
                        SFX.click()
                        self.modal_mode = self.saveload_return_modal
                    elif self.modal_mode in ("help", "menu"):
                        SFX.click()
                        self.modal_mode = None
                    elif self.modal_mode is None and self.screen_mode == "game" and not self.ai_turn_busy:
                        SFX.click()
                        self.modal_mode = "menu"
                    elif self.fullscreen:
                        self.toggle_fullscreen()
                elif self.modal_mode == "battle":
                    self.ns_battle.handle_key(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                vx, vy = self.window_to_virtual(event.pos)
                self.on_mouse_down(vx, vy)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.dragging_slider = None
            elif event.type == pygame.MOUSEMOTION and self.dragging_slider:
                vx, _ = self.window_to_virtual(event.pos)
                self.update_slider_from_x(self.dragging_slider, vx)

    def update_slider_from_x(self, key: str, vx: int) -> None:
        if key not in self.slider_rects:
            return
        rect, max_val = self.slider_rects[key]
        if max_val <= 0:
            self.send_vals[key] = 0
            return
        ratio = max(0.0, min(1.0, (vx - rect.x) / max(1, rect.w)))
        raw = int(round((ratio * max_val) / 5.0)) * 5
        self.send_vals[key] = max(0, min(max_val, raw))

    def province_at(self, mx: float, my: float) -> Optional[Dict[str, Any]]:
        st = self.engine.get_state()
        if not st:
            return None
        for p in st["provinces"].values():
            if math.hypot(mx - p["x"], my - p["y"]) <= 24:
                return p
        for p in st["provinces"].values():
            if point_in_poly(mx, my, p["poly"]):
                return p
        return None

    def on_mouse_down(self, vx: int, vy: int) -> None:
        # 1. Active modal buttons take priority
        for rect, cb in self.buttons:
            if rect.collidepoint(vx, vy):
                cb()
                return

        if self.modal_mode == "battle" and self.battle_canvas_rect.collidepoint(vx, vy):
            self.ns_battle.handle_canvas_click(vx - self.battle_canvas_rect.x, vy - self.battle_canvas_rect.y)
            return

        if self.modal_mode is not None:
            return

        if self.screen_mode != "game":
            return

        # Sliders in march panel
        for key, (srect, _maxv) in self.slider_rects.items():
            if srect.inflate(10, 12).collidepoint(vx, vy):
                self.dragging_slider = key
                self.update_slider_from_x(key, vx)
                return

        # Advisor box click
        if self.advisor_rect.collidepoint(vx, vy):
            st = self.engine.get_state()
            if st:
                SFX.advisor_voice()
                emo, txt = self.get_situational_advice(st)
                self.set_advisor(emo, txt)
            return

        # Map click
        if self.map_rect.collidepoint(vx, vy):
            st = self.engine.get_state()
            if not st or self.ai_turn_busy:
                return
            mx = vx - self.map_rect.x
            my = vy - self.map_rect.y
            clicked = self.province_at(mx, my)
            if not clicked:
                return
            if st["marchMode"] and st["selectedId"]:
                origin = st["provinces"][st["selectedId"]]
                valid = self.get_valid_map_targets(st, origin)
                if clicked["id"] in valid:
                    if st["raidModeType"]:
                        self.execute_raid_to(clicked["id"], st["raidModeType"])
                    else:
                        self.execute_march_to(clicked["id"])
                    return
            SFX.select_city(voice=(clicked["owner"] == st["playerFaction"]))
            st["marchMode"] = False
            st["raidModeType"] = None
            st["selectedId"] = clicked["id"]

    def update(self) -> None:
        now = pygame.time.get_ticks()
        dt = max(1.0, min(100.0, float(now - self.last_frame_ms)))
        self.last_frame_ms = now
        self._last_dt_ms = dt
        self.frame_tick += 1

        BGM.update()
        if self.modal_mode == "battle":
            AMBIENCE.set_scene("battle", self.weather)
        elif self.modal_mode == "raid":
            AMBIENCE.set_scene("raid", self.weather)
        elif self.screen_mode == "game":
            AMBIENCE.set_scene("map", self.weather)
        else:
            AMBIENCE.set_scene("menu", "clear")
        AMBIENCE.update(dt, SFX.is_muted())

        if self.screen_mode == "game":
            self.update_ai_playback()
            if self.modal_mode is None and not self.ai_turn_busy:
                if now - self.last_advisor_change > self.next_chatter_ms:
                    st = self.engine.get_state()
                    if st:
                        emo, txt = self.get_situational_advice(st)
                        self.set_advisor(emo, txt)
                        SFX.advisor_voice()
                        self.next_chatter_ms = FX_RNG.uniform(30000.0, 50000.0)
        if self.modal_mode == "battle":
            self.ns_battle.update(pygame.key.get_pressed())
        elif self.modal_mode == "raid":
            self.ns_raid.update()

    def render(self) -> None:
        self.buttons = []
        self.slider_rects = {}
        mouse_pos = self.window_to_virtual(pygame.mouse.get_pos())

        if self.screen_mode in ("splash", "title"):
            draw_title_backdrop(self.virtual, self.frame_tick)
        else:
            self.virtual.fill(C_BG_DEEP)

        if self.screen_mode == "splash":
            self.render_splash(mouse_pos)
        elif self.screen_mode == "title":
            self.render_title(mouse_pos)
        elif self.screen_mode == "game":
            self.render_game(mouse_pos)

        if self.modal_mode in ("battle", "raid"):
            self.render_battle_modal(mouse_pos)
        elif self.modal_mode == "help":
            self.render_help_modal(mouse_pos)
        elif self.modal_mode == "event":
            self.render_event_modal(mouse_pos)
        elif self.modal_mode == "gameover":
            self.render_gameover_modal(mouse_pos)
        elif self.modal_mode == "menu":
            self.render_menu_modal(mouse_pos)
        elif self.modal_mode in ("save", "load"):
            self.render_saveload_modal(mouse_pos)

        hov_key = None
        for rect, _cb in self.buttons:
            if rect.collidepoint(mouse_pos):
                hov_key = (rect.x, rect.y, rect.w, rect.h)
                break
        if hov_key != self.last_hover_key:
            if hov_key is not None:
                SFX.hover()
            self.last_hover_key = hov_key

        if self.crt_on:
            self.virtual.blit(self.crt_overlay, (0, 0))

        # Scale virtual -> screen
        self.screen.fill((12, 24, 46))
        scale, ox, oy, dw, dh = self._display_transform()
        if dw == LOGICAL_W and dh == LOGICAL_H:
            self.screen.blit(self.virtual, (ox, oy))
        else:
            scaled = pygame.transform.smoothscale(self.virtual, (dw, dh))
            self.screen.blit(scaled, (ox, oy))
        pygame.display.flip()

    def render_splash(self, mouse_pos: Tuple[int, int]) -> None:
        no_modal = self.modal_mode is None
        panel = pygame.Rect(LOGICAL_W // 2 - 280, LOGICAL_H // 2 - 205, 560, 410)
        draw_koei_box(self.virtual, panel, C_PANEL_BOT)

        badge = self.f_xs.render("1636 AD • IMPERIAL CHRONICLE", True, C_GOLD)
        self.virtual.blit(badge, (panel.centerx - badge.get_width() // 2, panel.y + 28))

        pulse = 0.5 + 0.5 * math.sin(self.frame_tick * 0.06)
        title_col = (
            int(C_BORDER_LIGHT[0] + (255 - C_BORDER_LIGHT[0]) * pulse),
            int(C_BORDER_LIGHT[1] + (242 - C_BORDER_LIGHT[1]) * pulse),
            int(C_BORDER_LIGHT[2] + (180 - C_BORDER_LIGHT[2]) * pulse),
        )
        t1 = self.f_title.render("DRAGON & BANNER", True, title_col)
        self.virtual.blit(t1, (panel.centerx - t1.get_width() // 2, panel.y + 68))

        sub = self.f_h3.render("THE MING – QING TRANSITION", True, C_TEXT_MAIN)
        self.virtual.blit(sub, (panel.centerx - sub.get_width() // 2, panel.y + 116))

        cp = self.f_sm.render("A Retro 16-Bit Imperial Strategy Chronicle", True, C_TEXT_MUTED)
        self.virtual.blit(cp, (panel.centerx - cp.get_width() // 2, panel.y + 150))

        btn_start = pygame.Rect(panel.centerx - 130, panel.y + 192, 260, 46)
        def on_start():
            SFX.gong()
            BGM.play("title_theme")
            self.screen_mode = "title"
        draw_retro_btn(self.virtual, btn_start, "> PRESS START", self.f_h2, mouse_pos, primary=True)
        if no_modal:
            self.buttons.append((btn_start, on_start))

        btn_load = pygame.Rect(panel.centerx - 130, panel.y + 252, 260, 34)
        draw_retro_btn(self.virtual, btn_load, "LOAD SAVED GAME", self.f_md, mouse_pos)
        if no_modal:
            self.buttons.append((btn_load, lambda: self.open_load_modal(None)))

        btn_scr = pygame.Rect(panel.centerx - 130, panel.y + 298, 260, 32)
        scr_lbl = "DISPLAY: FULLSCREEN (F11)" if self.fullscreen else "DISPLAY: WINDOWED (F11)"
        draw_retro_btn(self.virtual, btn_scr, scr_lbl, self.f_xs, mouse_pos)
        if no_modal:
            self.buttons.append((btn_scr, self.toggle_fullscreen))

        btn_quit = pygame.Rect(panel.centerx - 130, panel.y + 342, 260, 32)
        draw_retro_btn(self.virtual, btn_quit, "QUIT GAME", self.f_xs, mouse_pos)
        if no_modal:
            self.buttons.append((btn_quit, self.quit_game))

    def render_title(self, mouse_pos: Tuple[int, int]) -> None:
        no_modal = self.modal_mode is None
        panel = pygame.Rect(LOGICAL_W // 2 - 440, LOGICAL_H // 2 - 262, 880, 524)
        draw_koei_box(self.virtual, panel, C_PANEL_BOT)

        badge = self.f_xs.render("1636 AD • CHOOSE YOUR DYNASTY", True, C_GOLD)
        self.virtual.blit(badge, (panel.centerx - badge.get_width() // 2, panel.y + 22))
        pulse = 0.5 + 0.5 * math.sin(self.frame_tick * 0.06)
        title_col = (
            int(C_BORDER_LIGHT[0] + (255 - C_BORDER_LIGHT[0]) * pulse),
            int(C_BORDER_LIGHT[1] + (242 - C_BORDER_LIGHT[1]) * pulse),
            int(C_BORDER_LIGHT[2] + (180 - C_BORDER_LIGHT[2]) * pulse),
        )
        t1 = self.f_title.render("DRAGON & BANNER", True, title_col)
        self.virtual.blit(t1, (panel.centerx - t1.get_width() // 2, panel.y + 48))
        sub = self.f_h3.render("THE MING – QING TRANSITION", True, C_TEXT_MAIN)
        self.virtual.blit(sub, (panel.centerx - sub.get_width() // 2, panel.y + 92))

        intro = (
            "The Mandate of Heaven trembles. Beyond the Great Wall, the Eight Banners gather at Mukden. "
            "Within the Middle Kingdom, the Ming court defends Beijing—ready to fall back to Nanjing if "
            "the north is lost—while starving peasants and bandits ignite rebellions across the realm."
        )
        y = panel.y + 126
        for line in wrap_text(intro, self.f_sm, 800):
            s = self.f_sm.render(line, True, C_TEXT_MAIN)
            self.virtual.blit(s, (panel.centerx - s.get_width() // 2, y))
            y += 18

        # Qing & Ming Cards
        cards = [
            (
                "qing", "QING", "Capital: Mukden",
                "Command the Eight Banners. Superior cavalry and fierce momentum, but you must breach fortified Ming passes and weather southern rebellions.",
                "PLAY AS QING", C_QING, pygame.Rect(panel.x + 36, panel.y + 215, 390, 245),
            ),
            (
                "ming", "MING", "Capital: Beijing (Fallback: Nanjing)",
                "Defend the Great Ming. Rich provinces, strong city walls, and balanced infantry/archers, but beset by internal rebels and northern raids.",
                "PLAY AS MING", C_MING, pygame.Rect(panel.x + 454, panel.y + 215, 390, 245),
            ),
        ]
        for fac, name, meta, desc, pill, accent, crect in cards:
            hov = crect.collidepoint(mouse_pos)
            draw_koei_box(self.virtual, crect, (30, 54, 96) if hov else C_PANEL_INNER)
            pygame.draw.rect(self.virtual, accent, (crect.x + 4, crect.y + 4, crect.w - 8, 6))
            fimg = ASSETS.get_flag(fac)
            if fimg:
                self.virtual.blit(pygame.transform.scale(fimg, (36, 24)), (crect.x + 20, crect.y + 24))
            ns = self.f_h2.render(name, True, C_BORDER_LIGHT)
            self.virtual.blit(ns, (crect.x + 66, crect.y + 26))
            ms = self.f_xs.render(meta, True, C_GOLD)
            self.virtual.blit(ms, (crect.x + 20, crect.y + 62))
            dy = crect.y + 90
            for line in wrap_text(desc, self.f_sm, crect.w - 40):
                ds = self.f_sm.render(line, True, C_TEXT_MAIN)
                self.virtual.blit(ds, (crect.x + 20, dy))
                dy += 18
            pbtn = pygame.Rect(crect.x + 20, crect.bottom - 52, crect.w - 40, 34)
            draw_retro_btn(self.virtual, pbtn, pill, self.f_md, mouse_pos, primary=True)
            if no_modal:
                self.buttons.append((crect, lambda f=fac: self.start_campaign(f)))

        btn_load = pygame.Rect(panel.centerx - 320, panel.bottom - 42, 200, 28)
        draw_retro_btn(self.virtual, btn_load, "LOAD SAVED GAME", self.f_xs, mouse_pos)
        if no_modal:
            self.buttons.append((btn_load, lambda: self.open_load_modal(None)))

        btn_scr = pygame.Rect(panel.centerx - 105, panel.bottom - 42, 210, 28)
        draw_retro_btn(self.virtual, btn_scr, "FULLSCREEN (F11)" if not self.fullscreen else "WINDOWED (F11)", self.f_xs, mouse_pos)
        if no_modal:
            self.buttons.append((btn_scr, self.toggle_fullscreen))

        btn_quit = pygame.Rect(panel.centerx + 120, panel.bottom - 42, 200, 28)
        draw_retro_btn(self.virtual, btn_quit, "QUIT GAME", self.f_xs, mouse_pos)
        if no_modal:
            self.buttons.append((btn_quit, self.quit_game))

    def render_game(self, mouse_pos: Tuple[int, int]) -> None:
        st = self.engine.get_state()
        if not st:
            return
        no_modal = self.modal_mode is None
        now = pygame.time.get_ticks()

        # Season change detection -> roll weather, update ambience, show season card
        s_key = (st["year"], st["seasonIdx"], st["turn"])
        if s_key != self.last_season_key:
            self.last_season_key = s_key
            self.weather = roll_weather(st["seasonIdx"])
            self.map_renderer.set_weather(self.weather)
            AMBIENCE.set_scene("map", self.weather)
            flavor = FX_RNG.choice(SEASON_FLAVOR[st["seasonIdx"]])
            self.season_card_text = (
                f"{SEASONS[st['seasonIdx']]} {st['year']}",
                f"{flavor}  |  {WEATHER_LABELS[self.weather]}",
            )
            self.season_card_until = now + 2600

        # Animated gold counter
        real_gold = float(st["gold"][st["playerFaction"]])
        if self.displayed_gold is None:
            self.displayed_gold = real_gold
        else:
            diff = real_gold - self.displayed_gold
            if abs(diff) >= 1.0:
                if now > self.gold_flash_until and abs(diff) >= 2.0:
                    if diff > 0:
                        self.gold_flash_col = C_GOOD
                        self.gold_flash_until = now + 700
                        SFX.coin()
                    else:
                        self.gold_flash_col = C_DANGER
                        self.gold_flash_until = now + 700
                self.displayed_gold += diff * 0.15
                if abs(real_gold - self.displayed_gold) < 1.0:
                    self.displayed_gold = real_gold
            else:
                self.displayed_gold = real_gold

        # 1. Top Bar
        top_r = pygame.Rect(16, 10, LOGICAL_W - 32, 46)
        draw_koei_box(self.virtual, top_r, C_PANEL_TOP)

        season = SEASONS[st["seasonIdx"]]
        tl = self.f_md.render(f"TURN {st['turn']} • {season} {st['year']}", True, C_GOLD)
        self.virtual.blit(tl, (top_r.x + 12, top_r.y + 15))

        fimg = ASSETS.get_flag(st["playerFaction"])
        if fimg:
            self.virtual.blit(pygame.transform.scale(fimg, (24, 16)), (top_r.x + 205, top_r.y + 15))
        fb_col = C_QING if st["playerFaction"] == "qing" else C_MING
        fb_r = pygame.Rect(top_r.x + 235, top_r.y + 11, 56, 24)
        pygame.draw.rect(self.virtual, fb_col, fb_r)
        pygame.draw.rect(self.virtual, C_BORDER_LIGHT, fb_r, 1)
        fb_t = self.f_xs.render(st["playerFaction"].upper(), True, (255, 255, 255))
        self.virtual.blit(fb_t, (fb_r.centerx - fb_t.get_width() // 2, fb_r.centery - fb_t.get_height() // 2))

        gold_col = self.gold_flash_col if now < self.gold_flash_until else C_GOLD
        stats = [
            ("GOLD", f"{int(round(self.displayed_gold))}g", gold_col),
            ("ORDERS", f"{st['ordersLeft']}/3", C_TEXT_MAIN),
            ("CITIES", str(len(self.engine.get_faction_provinces(st["playerFaction"]))), C_TEXT_MAIN),
            ("TROOPS", str(self.engine.get_faction_troop_count(st["playerFaction"])), C_TEXT_MAIN),
            ("REBELS", str(len(self.engine.get_faction_provinces("rebel"))), C_TEXT_MUTED),
        ]
        sx = top_r.x + 305
        for lbl, val, vcol in stats:
            pr = pygame.Rect(sx, top_r.y + 7, 74, 32)
            pygame.draw.rect(self.virtual, C_PANEL_INNER, pr)
            pygame.draw.rect(self.virtual, (94, 124, 168), pr, 1)
            ls = self.f_xs.render(lbl, True, C_TEXT_MUTED)
            vs = self.f_xs.render(val, True, vcol)
            self.virtual.blit(ls, (pr.centerx - ls.get_width() // 2, pr.y + 3))
            self.virtual.blit(vs, (pr.centerx - vs.get_width() // 2, pr.y + 16))
            sx += 80

        # Top Action Buttons
        bx = top_r.right - 108
        btn_end = pygame.Rect(bx, top_r.y + 8, 98, 30)
        draw_retro_btn(self.virtual, btn_end, "END TURN »", self.f_xs, mouse_pos, primary=True, disabled=self.ai_turn_busy or bool(st["gameOver"]))
        if no_modal and not self.ai_turn_busy:
            self.buttons.append((btn_end, self.handle_end_turn))

        toggles = [
            ("MENU", lambda: (SFX.click(), setattr(self, "modal_mode", "menu"))),
            ("SFX:" + ("OFF" if SFX.is_muted() else "ON"), lambda: SFX.toggle_mute()),
            ("BGM:" + ("OFF" if BGM.is_muted() else "ON"), lambda: BGM.toggle_mute()),
            ("BGM>", self.next_bgm_track),
            ("CRT:" + ("ON" if self.crt_on else "OFF"), lambda: setattr(self, "crt_on", not self.crt_on)),
            ("FULL" if not self.fullscreen else "WIN", self.toggle_fullscreen),
            ("HELP", lambda: (SFX.help_chime(), setattr(self, "modal_mode", "help"))),
        ]
        bx -= 60
        for t_lbl, t_cb in toggles:
            tr = pygame.Rect(bx, top_r.y + 10, 56, 26)
            draw_retro_btn(self.virtual, tr, t_lbl, self.f_xs, mouse_pos)
            if no_modal:
                self.buttons.append((tr, t_cb))
            bx -= 59

        # 2. Map Frame + Hover Province Hit Test
        self.map_rect = pygame.Rect(16, 66, 900, 580)
        hov_prov = None
        if no_modal and self.map_rect.collidepoint(mouse_pos):
            hov_prov = self.province_at(mouse_pos[0] - self.map_rect.x, mouse_pos[1] - self.map_rect.y)
        self.map_renderer.hover_id = hov_prov["id"] if hov_prov else None

        draw_koei_box(self.virtual, self.map_rect, C_PANEL_BOT)
        sel = st["provinces"].get(st["selectedId"])
        valid_targets = self.get_valid_map_targets(st, sel)
        self.map_renderer.draw_map(self.map_surface, st, valid_targets)
        self.virtual.blit(self.map_surface, self.map_rect.topleft)

        # Map Legend
        leg_r = pygame.Rect(self.map_rect.x + 10, self.map_rect.bottom - 30, 460, 22)
        self.virtual.blit(self._leg_bg, leg_r.topleft)
        pygame.draw.rect(self.virtual, C_BORDER_DARK, leg_r, 1)
        leg_items = [("Ming", C_MING, "dot"), ("Qing", C_QING, "dot"), ("Rebels/Tribes", C_REBEL, "dot"), ("Fortified", C_TEXT_MAIN, "fort"), ("Capital", C_GOLD, "star")]
        lx = leg_r.x + 10
        for ltxt, lcol, lkind in leg_items:
            if lkind == "dot":
                pygame.draw.circle(self.virtual, lcol, (lx + 5, leg_r.centery), 4)
            elif lkind == "fort":
                pygame.draw.rect(self.virtual, lcol, (lx + 1, leg_r.centery - 4, 8, 8), 2)
            elif lkind == "star":
                draw_star(self.virtual, lcol, lx + 5, leg_r.centery, 5.5, 2.3)
            ls = self.f_xs.render(ltxt, True, C_TEXT_MAIN)
            self.virtual.blit(ls, (lx + 14, leg_r.centery - ls.get_height() // 2))
            lx += ls.get_width() + 26

        # Rumor Ticker Bar (to the right of legend, pure ASCII)
        rumor_r = pygame.Rect(self.map_rect.x + 480, self.map_rect.bottom - 30, 410, 22)
        self._rumor_bar.fill((9, 19, 38, 210))
        r_str = f"RUMORS: {self.rumor_text}"
        r_surf = self.f_xs.render(r_str, True, C_BORDER_LIGHT)
        self.rumor_x -= 40.0 * (self._last_dt_ms / 1000.0)
        if self.rumor_x < -r_surf.get_width() - 20:
            self.rumor_text = FX_RNG.choice(RUMORS)
            self.rumor_x = float(rumor_r.w + 10)
        self._rumor_bar.blit(r_surf, (int(self.rumor_x), (22 - r_surf.get_height()) // 2))
        self.virtual.blit(self._rumor_bar, rumor_r.topleft)
        pygame.draw.rect(self.virtual, C_BORDER_DARK, rumor_r, 1)

        # Map Hover Tooltip (pure ASCII, clamped inside map_rect)
        if hov_prov is not None:
            o_lbl = self.get_faction_label(hov_prov["owner"], hov_prov)
            w_str = f"Wall: {hov_prov['wall']}/{hov_prov['maxWall']}" if hov_prov["maxWall"] > 0 else "Open"
            t_lbl = TERRAIN[hov_prov["terrain"]]["label"]
            l1 = f"{hov_prov['name']} ({o_lbl})"
            l2 = f"Troops: {total_troops(hov_prov['troops'])} | {w_str} | {t_lbl}"
            s1 = self.f_xs.render(l1, True, C_BORDER_LIGHT)
            s2 = self.f_xs.render(l2, True, C_TEXT_MAIN)
            tw = max(s1.get_width(), s2.get_width()) + 16
            th = 38
            tx = min(self.map_rect.right - tw - 6, max(self.map_rect.x + 6, mouse_pos[0] + 14))
            ty = min(self.map_rect.bottom - th - 36, max(self.map_rect.y + 6, mouse_pos[1] - th - 6))
            tr = pygame.Rect(tx, ty, tw, th)
            draw_koei_box(self.virtual, tr, (12, 22, 42))
            self.virtual.blit(s1, (tr.x + 8, tr.y + 5))
            self.virtual.blit(s2, (tr.x + 8, tr.y + 20))

        # Map Banner
        if self.banner_text and now < self.banner_until:
            bs = self.f_md.render(self.banner_text, True, C_BORDER_LIGHT)
            br = pygame.Rect(self.map_rect.centerx - bs.get_width() // 2 - 16, self.map_rect.y + 14, bs.get_width() + 32, 30)
            draw_koei_box(self.virtual, br, (12, 22, 42))
            self.virtual.blit(bs, (br.x + 16, br.y + 7))

        # Sliding Season Card (drawn after map, before right panel, non-blocking)
        if now < self.season_card_until:
            total_ms = 2600.0
            elapsed = total_ms - float(self.season_card_until - now)
            if elapsed < 300.0:
                prog = elapsed / 300.0
                ease = 1.0 - (1.0 - prog) * (1.0 - prog)
            elif elapsed > total_ms - 300.0:
                prog = (total_ms - elapsed) / 300.0
                ease = 1.0 - (1.0 - prog) * (1.0 - prog)
            else:
                ease = 1.0
            card_w, card_h = 520, 68
            cy = int(round((self.map_rect.y - card_h - 10) + ease * (card_h + 26)))
            card_r = pygame.Rect(self.map_rect.centerx - card_w // 2, cy, card_w, card_h)
            prev_c = self.virtual.get_clip()
            self.virtual.set_clip(self.map_rect)
            draw_koei_box(self.virtual, card_r, (16, 30, 58))
            st1 = self.f_h2.render(self.season_card_text[0], True, C_GOLD)
            st2 = self.f_xs.render(self.season_card_text[1], True, C_TEXT_MAIN)
            self.virtual.blit(st1, (card_r.centerx - st1.get_width() // 2, card_r.y + 12))
            self.virtual.blit(st2, (card_r.centerx - st2.get_width() // 2, card_r.y + 40))
            self.virtual.set_clip(prev_c)

        # 3. Right Command Panel
        cmd_r = pygame.Rect(928, 66, 336, 580)
        draw_koei_box(self.virtual, cmd_r, C_PANEL_BOT)
        self.render_command_panel(cmd_r, st, sel, mouse_pos, no_modal)

        # 4. Bottom Chronicle Log
        log_r = pygame.Rect(16, 656, LOGICAL_W - 32, 94)
        draw_koei_box(self.virtual, log_r, C_PANEL_BOT)
        lh = self.f_xs.render("IMPERIAL CHRONICLE & SCOUT REPORTS", True, C_GOLD)
        self.virtual.blit(lh, (log_r.x + 12, log_r.y + 6))
        prev_clip = self.virtual.get_clip()
        self.virtual.set_clip(log_r.inflate(-16, -8))
        ly = log_r.y + 24
        max_lw = log_r.w - 24
        for entry in st["logs"][:4]:
            lcol = (
                C_GOOD if entry["type"] == "good"
                else (C_GOLD if entry["type"] == "capital"
                      else ((255, 130, 120) if entry["type"] in ("battle", "rebel") else C_TEXT_MAIN))
            )
            txt = f"[T{entry['turn']} {entry['stamp']}] {entry['text']}"
            while len(txt) > 10 and self.f_xs.size(txt)[0] > max_lw:
                txt = txt[:-4] + "..."
            ls = self.f_xs.render(txt, True, lcol)
            self.virtual.blit(ls, (log_r.x + 12, ly))
            ly += 16
        self.virtual.set_clip(prev_clip)

    def render_command_panel(
        self,
        cmd_r: pygame.Rect,
        st: Dict[str, Any],
        p: Optional[Dict[str, Any]],
        mouse_pos: Tuple[int, int],
        no_modal: bool,
    ) -> None:
        # Advisor Box (clickable for random advice, with hover highlight)
        self.advisor_rect = pygame.Rect(cmd_r.x + 10, cmd_r.y + 8, cmd_r.w - 20, 82)
        adv_hov = no_modal and self.advisor_rect.collidepoint(mouse_pos)
        pygame.draw.rect(self.virtual, (34, 62, 108) if adv_hov else C_PANEL_INNER, self.advisor_rect)
        pygame.draw.rect(self.virtual, C_BORDER_LIGHT if adv_hov else C_BORDER_DARK, self.advisor_rect, 2 if adv_hov else 1)
        prev_clip = self.virtual.get_clip()
        self.virtual.set_clip(self.advisor_rect.inflate(-4, -4))
        p_img = ASSETS.get_portrait(f"{st['playerFaction']}_{self.advisor_emotion}")
        if p_img:
            bob_y = int(round(math.sin(self.frame_tick * 0.05) * 1.5))
            blit_aspect_fit(self.virtual, p_img, pygame.Rect(self.advisor_rect.x + 6, self.advisor_rect.y + 5 + bob_y, 56, 72))
        atitle = "QING BANNER COUNSELOR" if st["playerFaction"] == "qing" else "MING COURT COUNSELOR"
        self.virtual.blit(self.f_xs.render(atitle, True, C_GOLD), (self.advisor_rect.x + 70, self.advisor_rect.y + 6))
        hint_lbl = "[CLICK!]" if adv_hov else "[?]"
        hint_s = self.f_xs.render(hint_lbl, True, C_BORDER_LIGHT if adv_hov else C_TEXT_MUTED)
        self.virtual.blit(hint_s, (self.advisor_rect.right - hint_s.get_width() - 6, self.advisor_rect.y + 6))
        ay = self.advisor_rect.y + 23
        for line in wrap_text(self.advisor_text, self.f_xs, self.advisor_rect.w - 78)[:3]:
            self.virtual.blit(self.f_xs.render(line, True, C_TEXT_MAIN), (self.advisor_rect.x + 70, ay))
            ay += 15
        self.virtual.set_clip(prev_clip)

        if not p:
            return

        # Province Header
        is_cap = p["id"] == st["capitals"]["ming"] or p["id"] == st["capitals"]["qing"]
        is_mongol = p["owner"] == "rebel" and (p["id"] == "chahar" or p.get("rebelType") == "mongol")
        is_wild_manchu = p["owner"] == "rebel" and (p["id"] == "mukden" or p.get("rebelType") == "wild_manchu")
        pname = p["name"].upper()
        name_x = cmd_r.x + 12
        if is_cap:
            draw_star(self.virtual, C_GOLD, name_x + 7, cmd_r.y + 108, 7.0, 3.0)
            name_x += 18
        self.virtual.blit(self.f_h2.render(pname, True, C_BORDER_LIGHT), (name_x, cmd_r.y + 98))

        owner_lbl = (
            "MONGOLIAN TRIBES" if is_mongol
            else ("WILD MANCHU" if is_wild_manchu else ("REBELS" if p["owner"] == "rebel" else p["owner"].upper()))
        )
        fimg = ASSETS.get_flag(self.get_flag_key(p["owner"], p))
        if fimg:
            self.virtual.blit(pygame.transform.scale(fimg, (21, 14)), (cmd_r.right - 135, cmd_r.y + 101))
        ocol = C_QING if p["owner"] == "qing" else (C_MING if p["owner"] == "ming" else C_REBEL)
        otag_r = pygame.Rect(cmd_r.right - 110, cmd_r.y + 98, 98, 20)
        pygame.draw.rect(self.virtual, ocol, otag_r)
        ot_s = self.f_xs.render(owner_lbl[:12], True, (255, 255, 255))
        self.virtual.blit(ot_s, (otag_r.centerx - ot_s.get_width() // 2, otag_r.centery - ot_s.get_height() // 2))

        sub = (
            f"{p['owner'].upper()} Imperial Capital" if is_cap
            else ("Mongolian Tribes (Steppe Banners)" if is_mongol
                  else ("Wild Manchu Tribes (Jurchen Raiders)" if is_wild_manchu
                        else ("Bordering Rebels (-20% Inc, Slowed)" if self.engine.has_rebel_neighbor(p) else "Strategic Province")))
        )
        self.virtual.blit(self.f_xs.render(sub, True, C_TEXT_MUTED), (cmd_r.x + 12, cmd_r.y + 122))

        # 2x2 Info Grid
        eff_inc = self.engine.get_effective_income(p)
        inc_txt = f"{eff_inc}g (base {p['income']})" if eff_inc < p["income"] else f"{p['income']}g"
        wall_txt = f"{p['wall']} / {p['maxWall']}" if p["maxWall"] > 0 else "None (Open)"
        ucol = (255, 122, 115) if p["unrest"] >= 40 else (C_WARN if p["unrest"] >= 25 else C_GOOD)
        cells = [
            ("TERRAIN", TERRAIN[p["terrain"]]["label"], C_TEXT_MAIN),
            ("INCOME", inc_txt, C_GOLD),
            ("WALL / SIEGE", wall_txt, C_TEXT_MAIN),
            ("UNREST", f"{p['unrest']}%", ucol),
        ]
        for idx, (clbl, cval, cvcol) in enumerate(cells):
            cx = cmd_r.x + 12 + (idx % 2) * 158
            cy = cmd_r.y + 144 + (idx // 2) * 40
            cr = pygame.Rect(cx, cy, 152, 34)
            pygame.draw.rect(self.virtual, C_PANEL_INNER, cr)
            pygame.draw.rect(self.virtual, (60, 88, 130), cr, 1)
            prev_c = self.virtual.get_clip()
            self.virtual.set_clip(cr.inflate(-4, -2))
            self.virtual.blit(self.f_xs.render(clbl, True, C_TEXT_MUTED), (cx + 6, cy + 3))
            self.virtual.blit(self.f_xs.render(cval, True, cvcol), (cx + 6, cy + 17))
            self.virtual.set_clip(prev_c)

        # Garrison Box
        gr = pygame.Rect(cmd_r.x + 12, cmd_r.y + 230, cmd_r.w - 24, 72)
        pygame.draw.rect(self.virtual, C_PANEL_INNER, gr)
        pygame.draw.rect(self.virtual, (60, 88, 130), gr, 1)
        self.virtual.blit(self.f_xs.render("GARRISON FORCES", True, C_GOLD), (gr.x + 8, gr.y + 5))
        t_rows = [
            ("INF", "Infantry", p["troops"]["inf"], (90, 140, 210)),
            ("ARC", "Archers", p["troops"]["arc"], (82, 196, 123)),
            ("CAV", "Cavalry", p["troops"]["cav"], (229, 169, 60)),
        ]
        for idx, (short, tname, cnt, badge_c) in enumerate(t_rows):
            ry = gr.y + 23 + idx * 16
            pygame.draw.rect(self.virtual, badge_c, (gr.x + 8, ry, 28, 13))
            self.virtual.blit(self.f_xs.render(short, True, (10, 15, 25)), (gr.x + 11, ry))
            self.virtual.blit(self.f_xs.render(tname, True, C_TEXT_MAIN), (gr.x + 42, ry))
            cs = self.f_xs.render(str(cnt), True, C_BORDER_LIGHT)
            self.virtual.blit(cs, (gr.right - cs.get_width() - 10, ry))

        # Orders / March / Foreign Note
        is_mine = p["owner"] == st["playerFaction"]
        no_orders = self.ai_turn_busy or st["ordersLeft"] <= 0 or bool(st["gameOver"])
        oy = cmd_r.y + 312

        if is_mine and not st["marchMode"]:
            self.virtual.blit(self.f_xs.render("COMMAND ORDERS (1 ORDER EACH)", True, C_GOLD), (cmd_r.x + 12, oy))
            self.virtual.blit(self.f_xs.render("RECRUIT TROOPS (+25 per order)", True, C_TEXT_MUTED), (cmd_r.x + 12, oy + 18))
            gold = st["gold"][st["playerFaction"]]
            rec_btns = [
                ("inf", "+25 INF", "40g"),
                ("arc", "+25 ARC", "50g"),
                ("cav", "+25 CAV", "70g"),
            ]
            for idx, (tk, lbl, cost_s) in enumerate(rec_btns):
                br = pygame.Rect(cmd_r.x + 12 + idx * 106, oy + 36, 98, 40)
                dis = no_orders or gold < TROOPS[tk]["cost"]
                draw_retro_btn(self.virtual, br, lbl, self.f_xs, mouse_pos, disabled=dis, sublabel=cost_s)
                if no_modal and not dis:
                    self.buttons.append((br, lambda k=tk: self.handle_recruit(k)))

            bm = pygame.Rect(cmd_r.x + 12, oy + 88, cmd_r.w - 24, 34)
            dis_m = no_orders or total_troops(p["troops"]) <= 0
            draw_retro_btn(self.virtual, bm, ">> MARCH / ATTACK NEIGHBOR", self.f_xs, mouse_pos, disabled=dis_m)
            if no_modal and not dis_m:
                self.buttons.append((bm, self.handle_start_march))

            has_enemy_nb = any(st["provinces"][nid]["owner"] != st["playerFaction"] for nid in p["neighbors"])
            can_raid = not no_orders and has_enemy_nb and total_troops(p["troops"]) >= 15
            brc = pygame.Rect(cmd_r.x + 12, oy + 130, 152, 32)
            brt = pygame.Rect(cmd_r.x + 172, oy + 130, 152, 32)
            draw_retro_btn(self.virtual, brc, "CARAVAN RAID", self.f_xs, mouse_pos, disabled=not can_raid)
            draw_retro_btn(self.virtual, brt, "LOOT VILLAGE", self.f_xs, mouse_pos, disabled=not can_raid)
            if no_modal and can_raid:
                self.buttons.append((brc, lambda: self.start_raid_picker("caravan")))
                self.buttons.append((brt, lambda: self.start_raid_picker("town")))

            bf = pygame.Rect(cmd_r.x + 12, oy + 170, cmd_r.w - 24, 34)
            dis_f = no_orders or gold < 45
            draw_retro_btn(self.virtual, bf, "REPAIR WALLS & PACIFY (45g)", self.f_xs, mouse_pos, disabled=dis_f)
            if no_modal and not dis_f:
                self.buttons.append((bf, self.handle_fortify))

        elif is_mine and st["marchMode"]:
            is_raid = bool(st["raidModeType"])
            title_t = (
                ("SELECT CARAVAN RAID TARGET" if st["raidModeType"] == "caravan" else "SELECT VILLAGE TO LOOT")
                if is_raid
                else "SELECT TARGET & TROOPS TO SEND"
            )
            self.virtual.blit(self.f_xs.render(title_t, True, C_GOLD), (cmd_r.x + 12, oy))
            ty = oy + 18
            if not is_raid:
                for tk, tlbl in (("inf", "Infantry"), ("arc", "Archers"), ("cav", "Cavalry")):
                    max_v = p["troops"][tk]
                    self.send_vals[tk] = min(self.send_vals[tk], max_v)
                    self.virtual.blit(self.f_xs.render(f"{tlbl}: {self.send_vals[tk]}/{max_v}", True, C_TEXT_MAIN), (cmd_r.x + 12, ty))
                    srect = pygame.Rect(cmd_r.x + 150, ty + 3, 168, 8)
                    pygame.draw.rect(self.virtual, (15, 25, 45), srect)
                    pygame.draw.rect(self.virtual, (94, 124, 168), srect, 1)
                    frac = (self.send_vals[tk] / max_v) if max_v > 0 else 0.0
                    kx = int(srect.x + frac * srect.w)
                    pygame.draw.rect(self.virtual, C_GOLD, (kx - 5, srect.y - 4, 10, 16))
                    self.slider_rects[tk] = (srect, max_v)
                    ty += 21
                ty += 4

            cbtn = pygame.Rect(cmd_r.x + 12, cmd_r.bottom - 34, cmd_r.w - 24, 24)
            target_ids = [
                nid for nid in p["neighbors"]
                if not (is_raid and st["provinces"][nid]["owner"] == st["playerFaction"])
            ]
            avail_h = max(24, (cbtn.y - 4) - ty)
            step = min(27, max(21, avail_h // max(1, len(target_ids))))
            btn_h = max(19, step - 3)

            for nid in target_ids:
                nb = st["provinces"][nid]
                if is_raid:
                    verb = "RAID" if st["raidModeType"] == "caravan" else "LOOT"
                    lbl = f"{verb}: {nb['name']} ({self.get_faction_label(nb['owner'], nb)})"
                    cb = lambda tid=nid: self.execute_raid_to(tid, st["raidModeType"])
                else:
                    kind = (
                        "REINFORCE" if nb["owner"] == st["playerFaction"]
                        else ("ATTACK TRIBES" if (nb["owner"] == "rebel" and (nb["id"] in ("chahar", "mukden") or nb.get("rebelType") in ("mongol", "wild_manchu")))
                              else ("CLEAR REBELS" if nb["owner"] == "rebel" else "ATTACK"))
                    )
                    w_info = f" | W:{nb['wall']}" if nb["wall"] > 0 else ""
                    lbl = f"{kind}: {nb['name']} ({total_troops(nb['troops'])}tr{w_info})"
                    cb = lambda tid=nid: self.execute_march_to(tid)
                tbtn = pygame.Rect(cmd_r.x + 12, ty, cmd_r.w - 24, btn_h)
                draw_retro_btn(self.virtual, tbtn, lbl, self.f_xs, mouse_pos)
                if no_modal:
                    self.buttons.append((tbtn, cb))
                ty += step

            def on_cancel():
                SFX.click()
                st["marchMode"] = False
                st["raidModeType"] = None
            draw_retro_btn(self.virtual, cbtn, "CANCEL RAID" if is_raid else "CANCEL MARCH", self.f_xs, mouse_pos)
            if no_modal:
                self.buttons.append((cbtn, on_cancel))
        else:
            fn_r = pygame.Rect(cmd_r.x + 12, oy, cmd_r.w - 24, 118)
            pygame.draw.rect(self.virtual, C_PANEL_INNER, fn_r)
            pygame.draw.rect(self.virtual, C_BORDER_DARK, fn_r, 1)
            msg = (
                ("Mongolian Tribes territory. Steppe horsemen guard the grasslands and disrupt neighboring trade."
                 if is_mongol
                 else ("Wild Manchu Tribes (Yeren Jurchen) hold the northern forests and raid neighboring supply routes."
                       if is_wild_manchu
                       else "Greyed-out Rebel/Bandit territory. Slows neighboring economies, spreads unrest, and inflicts guerrilla attrition."))
                if p["owner"] == "rebel"
                else f"Controlled by {p['owner'].upper()}. Select an adjacent friendly province and click MARCH / ATTACK to invade."
            )
            prev_c = self.virtual.get_clip()
            self.virtual.set_clip(fn_r.inflate(-4, -4))
            ny = fn_r.y + 10
            for line in wrap_text(msg, self.f_xs, fn_r.w - 16):
                self.virtual.blit(self.f_xs.render(line, True, C_TEXT_MAIN), (fn_r.x + 8, ny))
                ny += 16
            self.virtual.set_clip(prev_c)

    def render_battle_modal(self, mouse_pos: Tuple[int, int]) -> None:
        dim = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        dim.fill((12, 24, 48, 205))
        self.virtual.blit(dim, (0, 0))

        box = pygame.Rect(LOGICAL_W // 2 - 360, LOGICAL_H // 2 - 265, 720, 530)
        draw_koei_box(self.virtual, box, C_PANEL_BOT)

        pending = self.current_pending
        if not pending:
            return
        is_raid = self.modal_mode == "raid"
        is_caravan = pending.get("raidType") == "caravan"
        v_name = pending.get("villageName") or f"{pending['targetName']} Village"

        title = (
            (f"SUPPLY CARAVAN RAID: {pending['targetName'].upper()}" if is_caravan else f"LOOT VILLAGE: {v_name.upper()}")
            if is_raid
            else f"BATTLE OF {pending['targetName'].upper()}"
        )
        self.virtual.blit(self.f_h2.render(title, True, C_BORDER_LIGHT), (box.x + 20, box.y + 14))

        phase_t = (
            ("CARAVAN RAID" if is_caravan else "LOOT VILLAGE")
            if is_raid
            else ("SIEGE LAYER" if self.battle_hud_snap.get("siegeActive") else "FIELD SKIRMISH")
        )
        p_surf = self.f_xs.render(phase_t, True, C_GOLD)
        self.virtual.blit(p_surf, (box.right - p_surf.get_width() - 20, box.y + 18))

        self.battle_canvas_rect = pygame.Rect(box.x + 20, box.y + 44, 680, 260)
        if is_raid:
            self.ns_raid.render(self.battle_surface)
        else:
            self.ns_battle.render(self.battle_surface)
        self.virtual.blit(self.battle_surface, self.battle_canvas_rect.topleft)
        pygame.draw.rect(self.virtual, C_BORDER_DARK, self.battle_canvas_rect, 2)

        # Squad bar (battle only)
        if not is_raid:
            sy = box.y + 312
            sel_t = self.battle_hud_snap.get("selectedType", "inf")
            for idx, (tk, lbl) in enumerate((("inf", "[1] INF"), ("arc", "[2] ARC"), ("cav", "[3] CAV"))):
                sr = pygame.Rect(box.x + 20 + idx * 78, sy, 72, 24)
                draw_retro_btn(self.virtual, sr, lbl, self.f_xs, mouse_pos, active=(sel_t == tk))
                self.buttons.append((sr, lambda k=tk: self.ns_battle.select_squad(k)))
            hint = self.f_xs.render("WASD/Arrows or Click: Move • Space: Volley/Charge", True, C_TEXT_MUTED)
            self.virtual.blit(hint, (box.right - hint.get_width() - 20, sy + 5))

        # HUD Row
        hy = box.y + 344
        atk_lbl = self.get_faction_label(pending["atkFaction"], pending)
        def_lbl = self.get_faction_label(pending["defFaction"], pending)
        atk_flag = ASSETS.get_flag(self.get_flag_key(pending["atkFaction"], pending))
        def_flag = ASSETS.get_flag(self.get_flag_key(pending["defFaction"], pending))
        atk_x = box.x + 20
        if atk_flag:
            self.virtual.blit(pygame.transform.scale(atk_flag, (21, 14)), (atk_x, hy))
            atk_x += 26
        self.virtual.blit(self.f_xs.render(atk_lbl, True, C_TEXT_MAIN), (atk_x, hy))
        def_w = self.f_xs.size(def_lbl)[0]
        def_x = box.right - 20 - def_w
        if def_flag:
            self.virtual.blit(pygame.transform.scale(def_flag, (21, 14)), (def_x - 26, hy))
        self.virtual.blit(self.f_xs.render(def_lbl, True, C_TEXT_MAIN), (def_x, hy))

        if is_raid:
            atk_c = f"RAIDERS: {self.battle_hud_snap.get('raidersLeft', 0)}"
            def_c = f"TARGETS LEFT: {self.battle_hud_snap.get('wagonsLeft', 0)}/{self.battle_hud_snap.get('totalWagons', 1)}"
            tot_w = max(1, self.battle_hud_snap.get("totalWagons", 1))
            rem_w = self.battle_hud_snap.get("wagonsLeft", 0)
            pct = 1.0 if self.battle_finished else ((tot_w - rem_w) / tot_w)
            bar_lbl = "RAID PROGRESS" if is_caravan else "LOOT PROGRESS"
            bar_txt = f"LOOT: {self.battle_hud_snap.get('loot', 0)}g"
        else:
            a = self.battle_hud_snap.get("atk", {"inf": 0, "arc": 0, "cav": 0})
            d = self.battle_hud_snap.get("def", {"inf": 0, "arc": 0, "cav": 0})
            atk_c = f"INF:{a['inf']} | ARC:{a['arc']} | CAV:{a['cav']}"
            def_c = f"INF:{d['inf']} | ARC:{d['arc']} | CAV:{d['cav']}"
            mw = self.battle_hud_snap.get("maxWall", 0)
            w = self.battle_hud_snap.get("wall", 0)
            pct = (w / mw) if mw > 0 else 0.0
            bar_lbl = "CITY WALLS"
            bar_txt = f"{w} / {mw}" if mw > 0 else "NO WALLS"

        self.virtual.blit(self.f_xs.render(atk_c, True, C_GOLD), (box.x + 20, hy + 18))
        self.virtual.blit(self.f_xs.render(def_c, True, C_GOLD), (box.right - 20 - self.f_xs.size(def_c)[0], hy + 18))

        # Center Bar
        bar_r = pygame.Rect(box.centerx - 95, hy + 16, 190, 14)
        self.virtual.blit(self.f_xs.render(bar_lbl, True, C_TEXT_MUTED), (box.centerx - self.f_xs.size(bar_lbl)[0] // 2, hy))
        pygame.draw.rect(self.virtual, (15, 25, 45), bar_r)
        pygame.draw.rect(self.virtual, C_GOLD if is_raid else C_DANGER, (bar_r.x, bar_r.y, int(bar_r.w * pct), bar_r.h))
        pygame.draw.rect(self.virtual, C_BORDER_DARK, bar_r, 1)
        bt_s = self.f_xs.render(bar_txt, True, C_TEXT_MAIN)
        self.virtual.blit(bt_s, (box.centerx - bt_s.get_width() // 2, hy + 33))

        # Battle Log
        log_r = pygame.Rect(box.x + 20, hy + 52, box.w - 40, 72)
        pygame.draw.rect(self.virtual, C_PANEL_INNER, log_r)
        pygame.draw.rect(self.virtual, (60, 88, 130), log_r, 1)
        prev_c = self.virtual.get_clip()
        self.virtual.set_clip(log_r.inflate(-4, -4))
        ly = log_r.y + 6
        for txt, col in self.battle_log_lines[-2:]:
            for line in wrap_text(txt, self.f_xs, log_r.w - 16)[:2]:
                if ly + 14 <= log_r.bottom - 2:
                    self.virtual.blit(self.f_xs.render(line, True, col), (log_r.x + 8, ly))
                ly += 15
        self.virtual.set_clip(prev_c)

        # Controls
        cy = box.bottom - 44
        if not self.battle_finished:
            if not is_raid:
                auto_on = self.battle_hud_snap.get("autoPlay", True)
                ba = pygame.Rect(box.x + 20, cy, 160, 30)
                draw_retro_btn(self.virtual, ba, f"AUTO-PLAY: {'ON' if auto_on else 'OFF'}", self.f_xs, mouse_pos)
                self.buttons.append((ba, lambda: self.battle_hud_snap.update({"autoPlay": self.ns_battle.toggle_auto_play()})))

            bf = pygame.Rect(box.right - 180, cy, 160, 30)
            draw_retro_btn(self.virtual, bf, "FAST RESOLVE »", self.f_xs, mouse_pos)
            self.buttons.append((bf, self.ns_raid.fast_resolve if is_raid else self.ns_battle.fast_resolve))
        else:
            bc = pygame.Rect(box.centerx - 90, cy, 180, 32)
            draw_retro_btn(self.virtual, bc, "CONTINUE", self.f_md, mouse_pos, primary=True)
            self.buttons.append((bc, lambda: (SFX.click(), self.play_next_battle())))

    def render_help_modal(self, mouse_pos: Tuple[int, int]) -> None:
        dim = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        dim.fill((12, 24, 48, 205))
        self.virtual.blit(dim, (0, 0))

        box = pygame.Rect(LOGICAL_W // 2 - 360, LOGICAL_H // 2 - 275, 720, 550)
        draw_koei_box(self.virtual, box, C_PANEL_BOT)
        self.virtual.blit(self.f_h2.render("FIELD MANUAL & RULES", True, C_BORDER_LIGHT), (box.x + 20, box.y + 16))
        bc = pygame.Rect(box.right - 100, box.y + 12, 80, 26)
        draw_retro_btn(self.virtual, bc, "CLOSE", self.f_xs, mouse_pos)
        self.buttons.append((bc, lambda: (SFX.click(), setattr(self, "modal_mode", None))))

        sections = [
            ("1. Victory & Capitals", "Qing begins with Mukden as capital. Ming begins with Beijing; if Beijing falls, the Ming court flees south and establishes Nanjing as its new capital! Capture the enemy's final capital (or all provinces) to win."),
            ("2. Troop Triangle", "Infantry (INF) > Cavalry, resilient in sieges. Archers (ARC) > Infantry, deadly on city walls. Cavalry (CAV) > Archers, dominant in plains/steppes, penalized in sieges."),
            ("3. Siege Layer (Anti-Snowballing)", "Fortified cities possess a Wall / Garrison Layer. Even if 0 field troops defend a fortified city, attackers must fight through the city's wall defenders before capturing it."),
            ("4. Rebels, Mongolian Tribes & Raids", "Random Rebel Uprisings flip unstable provinces to Rebels (-20% neighboring tax). In Chahar, Ming cannot sustain steppe campaigns: winning triggers a massive Mongol 2nd wave before Ming withdraws. Use Caravan Raids & Loot Village to plunder gold, and watch Logistics Attrition (>190 inland, >170 north of the Wall)."),
            ("5. Display & Menu Controls", "Press F11 or Alt+Enter (or click FULL/WIN) anytime for Windowed/Fullscreen. Press Esc for Imperial Menu (Save, Load, Title, Quit)."),
        ]
        prev_c = self.virtual.get_clip()
        self.virtual.set_clip(box.inflate(-16, -16))
        y = box.y + 52
        for h, body in sections:
            self.virtual.blit(self.f_h3.render(h, True, C_GOLD), (box.x + 20, y))
            y += 19
            for line in wrap_text(body, self.f_xs, box.w - 40):
                self.virtual.blit(self.f_xs.render(line, True, C_TEXT_MAIN), (box.x + 20, y))
                y += 14
            y += 9
        self.virtual.set_clip(prev_c)

    def render_event_modal(self, mouse_pos: Tuple[int, int]) -> None:
        ev = self.current_event
        if not ev:
            return
        dim = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        dim.fill((12, 24, 48, 205))
        self.virtual.blit(dim, (0, 0))

        box = pygame.Rect(LOGICAL_W // 2 - 310, LOGICAL_H // 2 - 235, 620, 470)
        draw_koei_box(self.virtual, box, C_PANEL_BOT)

        tag_s = self.f_xs.render(ev.get("tag", "EVENT"), True, C_GOLD)
        self.virtual.blit(tag_s, (box.right - tag_s.get_width() - 20, box.y + 20))
        title_max_w = box.w - 50 - tag_s.get_width()
        title_txt = ev["title"]
        while len(title_txt) > 8 and self.f_h2.size(title_txt)[0] > title_max_w:
            title_txt = title_txt[:-4] + "..."
        self.virtual.blit(self.f_h2.render(title_txt, True, C_BORDER_LIGHT), (box.x + 20, box.y + 16))

        st = self.engine.get_state()
        assert st is not None
        pkey = ev.get("portrait") or f"{st['playerFaction']}_{ev.get('emotion', 'happy')}"
        p_img = ASSETS.get_portrait(pkey)
        if p_img:
            p_box = pygame.Rect(box.x + 24, box.y + 52, 108, 120)
            pygame.draw.rect(self.virtual, C_PANEL_INNER, p_box)
            pygame.draw.rect(self.virtual, C_BORDER_DARK, p_box, 1)
            blit_aspect_fit(self.virtual, p_img, p_box.inflate(-6, -6))
        draw_event_art(self.event_art_surface, ev.get("art", "edict"), self.frame_tick)
        self.virtual.blit(self.event_art_surface, (box.x + 150, box.y + 52))

        choices = ev.get("choices") or [{"label": "CONTINUE"}]
        cw_side = (box.w - 40 - (len(choices) - 1) * 12) // len(choices)
        stack_choices = len(choices) > 1 and any(self.f_xs.size(ch["label"])[0] > cw_side - 14 for ch in choices)
        choices_h = (len(choices) * 38 + 8) if stack_choices else 48

        body_bottom = box.bottom - choices_h - 32
        prev_c = self.virtual.get_clip()
        self.virtual.set_clip(pygame.Rect(box.x + 16, box.y + 180, box.w - 32, body_bottom - (box.y + 180)))
        by = box.y + 184
        for line in wrap_text(ev["body"], self.f_sm, box.w - 44):
            self.virtual.blit(self.f_sm.render(line, True, C_TEXT_MAIN), (box.x + 22, by))
            by += 16
        self.virtual.set_clip(prev_c)

        if ev.get("effects"):
            ef_txt = ev["effects"]
            while len(ef_txt) > 10 and self.f_xs.size(ef_txt)[0] > box.w - 44:
                ef_txt = ef_txt[:-4] + "..."
            ef_s = self.f_xs.render(ef_txt, True, C_GOLD)
            self.virtual.blit(ef_s, (box.x + 22, body_bottom + 6))

        for idx, ch in enumerate(choices):
            if stack_choices:
                cr = pygame.Rect(box.x + 20, box.bottom - choices_h + idx * 38, box.w - 40, 32)
            else:
                cr = pygame.Rect(box.x + 20 + idx * (cw_side + 12), box.bottom - 52, cw_side, 34)
            draw_retro_btn(self.virtual, cr, ch["label"], self.f_xs, mouse_pos, primary=True)
            def on_choice(c=ch):
                SFX.click()
                if c.get("apply"):
                    c["apply"]()
                self.modal_mode = None
                self.show_next_event_popup()
            self.buttons.append((cr, on_choice))

    def render_gameover_modal(self, mouse_pos: Tuple[int, int]) -> None:
        st = self.engine.get_state()
        if not st or not st["gameOver"]:
            return
        dim = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        dim.fill((12, 24, 48, 215))
        self.virtual.blit(dim, (0, 0))

        box = pygame.Rect(LOGICAL_W // 2 - 300, LOGICAL_H // 2 - 220, 600, 440)
        draw_koei_box(self.virtual, box, C_PANEL_BOT)

        won = st["gameOver"]["winner"] == st["playerFaction"]
        t_lbl = "IMPERIAL VICTORY!" if won else "DYNASTY FALLEN"
        t_col = (255, 216, 107) if won else (255, 122, 115)
        ts = self.f_title.render(t_lbl, True, t_col)
        self.virtual.blit(ts, (box.centerx - ts.get_width() // 2, box.y + 24))

        rs = self.f_sm.render(st["gameOver"]["reason"], True, C_TEXT_MAIN)
        self.virtual.blit(rs, (box.centerx - rs.get_width() // 2, box.y + 72))

        summ = self.engine.get_campaign_summary()
        sc_r = pygame.Rect(box.x + 24, box.y + 104, box.w - 48, 56)
        pygame.draw.rect(self.virtual, C_PANEL_INNER, sc_r)
        pygame.draw.rect(self.virtual, C_BORDER_DARK, sc_r, 1)
        s1 = self.f_md.render(f"DYNASTY SCORE: {summ['score']}  •  RANK: {summ['rank']}", True, C_GOLD)
        s2 = self.f_xs.render(f"Cities: {summ['cities']}  |  Troops: {summ['troops']}  |  Gold: {summ['gold']}g", True, C_TEXT_MAIN)
        self.virtual.blit(s1, (sc_r.centerx - s1.get_width() // 2, sc_r.y + 8))
        self.virtual.blit(s2, (sc_r.centerx - s2.get_width() // 2, sc_r.y + 32))

        tl_r = pygame.Rect(box.x + 24, box.y + 172, box.w - 48, 194)
        pygame.draw.rect(self.virtual, C_PANEL_INNER, tl_r)
        pygame.draw.rect(self.virtual, (60, 88, 130), tl_r, 1)
        prev_c = self.virtual.get_clip()
        self.virtual.set_clip(tl_r.inflate(-8, -6))
        ty = tl_r.y + 10
        max_tw = tl_r.w - 20
        for line in summ["timeline"][:10]:
            txt = f"• {line}"
            while len(txt) > 10 and self.f_xs.size(txt)[0] > max_tw:
                txt = txt[:-4] + "..."
            self.virtual.blit(self.f_xs.render(txt, True, C_TEXT_MAIN), (tl_r.x + 10, ty))
            ty += 17
        self.virtual.set_clip(prev_c)

        br = pygame.Rect(box.centerx - 220, box.bottom - 52, 208, 36)
        def on_restart():
            SFX.click()
            BGM.play("title_theme")
            self.modal_mode = None
            self.screen_mode = "title"
        draw_retro_btn(self.virtual, br, "NEW CAMPAIGN", self.f_md, mouse_pos, primary=True)
        self.buttons.append((br, on_restart))

        bq = pygame.Rect(box.centerx + 12, box.bottom - 52, 208, 36)
        draw_retro_btn(self.virtual, bq, "QUIT TO DESKTOP", self.f_md, mouse_pos)
        self.buttons.append((bq, self.quit_game))

    def render_menu_modal(self, mouse_pos: Tuple[int, int]) -> None:
        dim = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        dim.fill((12, 24, 48, 205))
        self.virtual.blit(dim, (0, 0))

        box = pygame.Rect(LOGICAL_W // 2 - 200, LOGICAL_H // 2 - 195, 400, 390)
        draw_koei_box(self.virtual, box, C_PANEL_BOT)

        title = self.f_h2.render("IMPERIAL MENU", True, C_BORDER_LIGHT)
        self.virtual.blit(title, (box.centerx - title.get_width() // 2, box.y + 20))

        items = [
            ("RESUME CAMPAIGN", True, lambda: (SFX.click(), setattr(self, "modal_mode", None))),
            ("SAVE GAME", False, lambda: self.open_save_modal("menu")),
            ("LOAD GAME", False, lambda: self.open_load_modal("menu")),
            ("SWITCH TO " + ("WINDOWED" if self.fullscreen else "FULLSCREEN"), False, self.toggle_fullscreen),
            ("RETURN TO TITLE SCREEN", False, self.quit_to_title),
            ("QUIT TO DESKTOP", False, self.quit_game),
        ]
        y = box.y + 68
        for lbl, prim, cb in items:
            r = pygame.Rect(box.x + 36, y, box.w - 72, 40)
            draw_retro_btn(self.virtual, r, lbl, self.f_md, mouse_pos, primary=prim)
            self.buttons.append((r, cb))
            y += 50

    def render_saveload_modal(self, mouse_pos: Tuple[int, int]) -> None:
        is_save = self.modal_mode == "save"
        dim = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        dim.fill((12, 24, 48, 205))
        self.virtual.blit(dim, (0, 0))

        box = pygame.Rect(LOGICAL_W // 2 - 280, LOGICAL_H // 2 - 210, 560, 420)
        draw_koei_box(self.virtual, box, C_PANEL_BOT)

        title_t = "SAVE CAMPAIGN" if is_save else "LOAD CAMPAIGN"
        self.virtual.blit(self.f_h2.render(title_t, True, C_BORDER_LIGHT), (box.x + 20, box.y + 16))
        bc = pygame.Rect(box.right - 100, box.y + 14, 80, 26)
        draw_retro_btn(self.virtual, bc, "BACK", self.f_xs, mouse_pos)
        self.buttons.append((bc, lambda: (SFX.click(), setattr(self, "modal_mode", self.saveload_return_modal))))

        slots = [s for s in self.save_slots_cache if not (is_save and s["id"] == "autosave")]
        y = box.y + 62
        for slot in slots:
            meta = slot.get("meta")
            sr = pygame.Rect(box.x + 20, y, box.w - 40, 70)
            disabled = (not is_save) and (meta is None)
            hov = sr.collidepoint(mouse_pos) and not disabled
            draw_koei_box(self.virtual, sr, (34, 60, 106) if hov else C_PANEL_INNER)

            self.virtual.blit(self.f_md.render(slot["label"], True, C_GOLD), (sr.x + 14, sr.y + 10))
            if meta:
                info = f"{meta['faction'].upper()} • TURN {meta['turn']} ({meta['season']} {meta['year']}) • {meta['cities']} Cities • {meta['troops']} Troops"
                self.virtual.blit(self.f_xs.render(info, True, C_TEXT_MAIN), (sr.x + 14, sr.y + 32))
                self.virtual.blit(self.f_xs.render(f"Saved: {meta['savedAt']}", True, C_TEXT_MUTED), (sr.x + 14, sr.y + 49))
            else:
                self.virtual.blit(self.f_xs.render("— EMPTY SLOT —", True, C_TEXT_MUTED), (sr.x + 14, sr.y + 36))

            act_lbl = "SAVE HERE" if is_save else ("LOAD" if meta else "EMPTY")
            ar = pygame.Rect(sr.right - 104, sr.y + 19, 90, 32)
            draw_retro_btn(self.virtual, ar, act_lbl, self.f_xs, mouse_pos, primary=(is_save or bool(meta)), disabled=disabled)
            if not disabled:
                sid = slot["id"]
                if is_save:
                    self.buttons.append((sr, lambda s=sid: self.handle_save_slot(s)))
                else:
                    self.buttons.append((sr, lambda s=sid: self.handle_load_slot(s)))
            y += 82


def main() -> None:
    app = DragonBannerApp()
    app.run()
