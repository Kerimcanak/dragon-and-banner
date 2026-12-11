# Core game engine: state, economy, AI, auto-battle + siege layer, raids, rebel/bandit & imperial events
import copy
import datetime
import json
import math
import os
import random
from typing import Any, Callable, Dict, List, Optional

from .data import PROVINCES, SEASONS, TERRAIN, TROOPS
from .paths import get_save_dir

HAN_VILLAGES = [
    "Qinghe Village", "Zunhua Village", "Gaoyang Village", "Tongzhou Village",
    "Luanzhou Village", "Baoding Village", "Fengyang Village", "Suqian Village",
    "Anqing Village", "Jiujiang Village", "Huanggang Village", "Yanzhou Village",
]
LIAODONG_VILLAGES = [
    "Fushun Village", "Liaoyang Village", "Haicheng Village", "Tieling Village",
]
CHAHAR_CAMPS = [
    "Hohhot Camp", "Xilin Gol Camp", "Dolon Nor Camp", "Kharachin Aimag",
]


def clone_troops(t: Dict[str, int]) -> Dict[str, int]:
    return {"inf": int(t.get("inf", 0)), "arc": int(t.get("arc", 0)), "cav": int(t.get("cav", 0))}


def total_troops(t: Dict[str, int]) -> int:
    return int(t.get("inf", 0)) + int(t.get("arc", 0)) + int(t.get("cav", 0))


def js_round(val: float) -> int:
    # Standard half-up rounding for positive values, matching Math.round
    return int(math.floor(val + 0.5))


class GameEngine:
    def __init__(self) -> None:
        self.state: Optional[Dict[str, Any]] = None

    def init_game(self, player_faction: str) -> Dict[str, Any]:
        ai_faction = "ming" if player_faction == "qing" else "qing"
        provinces: Dict[str, Dict[str, Any]] = {}
        for p in PROVINCES:
            pc = copy.deepcopy(p)
            pc["wall"] = pc["maxWall"]
            pc["rebelType"] = None
            pc["chaharCooldown"] = 0
            pc["chaharStubborn"] = False
            pc["troops"] = clone_troops(pc["troops"])
            provinces[pc["id"]] = pc

        self.state = {
            "turn": 1,
            "year": 1636,
            "seasonIdx": 0,
            "playerFaction": player_faction,
            "aiFaction": ai_faction,
            "ordersLeft": 3,
            "gold": {"qing": 180, "ming": 220},
            "capitals": {"qing": "mukden", "ming": "beijing"},
            "mingRelocated": False,
            "qingRelocated": False,
            "bannersRallied": False,
            "selectedId": "mukden" if player_faction == "qing" else "beijing",
            "marchMode": False,
            "raidModeType": None,
            "provinces": provinces,
            "logs": [],
            "pendingEvents": [],
            "recentMarches": [],
            "aiActions": [],
            "triggeredMilestones": {},
            "timeline": [],
            "gameOver": None,
            "lastFlash": None,
        }

        self.add_log(
            f"1636: Campaign begins! {player_faction.upper()} takes command. Qing Capital: Mukden. Ming Capital: Beijing.",
            "capital",
        )
        self.state["timeline"].append(
            f"SPRING 1636: {player_faction.upper()} takes command at {self.state['capitals'][player_faction].upper()}."
        )
        return self.state

    def get_state(self) -> Optional[Dict[str, Any]]:
        return self.state

    def add_log(self, text: str, log_type: str = "normal") -> None:
        if not self.state:
            return
        season = SEASONS[self.state["seasonIdx"]]
        self.state["logs"].insert(0, {
            "turn": self.state["turn"],
            "stamp": f"{season} {self.state['year']}",
            "text": text,
            "type": log_type,
        })
        if len(self.state["logs"]) > 60:
            self.state["logs"].pop()

    def _rebel_type_for(self, prov_id: str, fallback: Optional[str] = None) -> str:
        if prov_id == "chahar":
            return "mongol"
        if prov_id == "mukden":
            return "wild_manchu"
        return fallback or "rebel"

    def _rebel_label(self, prov_id: Optional[str] = None, rebel_type: Optional[str] = None) -> str:
        if prov_id == "chahar" or rebel_type == "mongol":
            return "MONGOLIAN TRIBES"
        if prov_id == "mukden" or rebel_type == "wild_manchu":
            return "WILD MANCHU TRIBES"
        return "REBELS"

    def get_faction_provinces(self, faction: str) -> List[Dict[str, Any]]:
        assert self.state is not None
        return [p for p in self.state["provinces"].values() if p["owner"] == faction]

    def get_faction_troop_count(self, faction: str) -> int:
        return sum(total_troops(p["troops"]) for p in self.get_faction_provinces(faction))

    def has_rebel_neighbor(self, prov: Dict[str, Any]) -> bool:
        assert self.state is not None
        return any(self.state["provinces"][nid]["owner"] == "rebel" for nid in prov["neighbors"])

    def get_effective_income(self, prov: Dict[str, Any]) -> int:
        inc = prov["income"]
        if self.has_rebel_neighbor(prov):
            inc = math.floor(inc * 0.8)
        return inc

    def recruit(self, prov_id: str, troop_type: str) -> Dict[str, Any]:
        st = self.state
        if not st or st["gameOver"] or st["ordersLeft"] <= 0:
            return {"ok": False, "msg": "No orders left."}
        p = st["provinces"].get(prov_id)
        spec = TROOPS[troop_type]
        if not p or p["owner"] != st["playerFaction"]:
            return {"ok": False, "msg": "You do not own this province."}
        if st["gold"][st["playerFaction"]] < spec["cost"]:
            return {"ok": False, "msg": "Not enough Gold."}

        st["gold"][st["playerFaction"]] -= spec["cost"]
        p["troops"][troop_type] += spec["batch"]
        st["ordersLeft"] -= 1
        self.add_log(f"Recruited +{spec['batch']} {spec['name']} in {p['name']} (-{spec['cost']}g).", "good")
        return {"ok": True}

    def fortify_and_pacify(self, prov_id: str) -> Dict[str, Any]:
        st = self.state
        if not st or st["gameOver"] or st["ordersLeft"] <= 0:
            return {"ok": False, "msg": "No orders left."}
        p = st["provinces"].get(prov_id)
        cost = 45
        if not p or p["owner"] != st["playerFaction"]:
            return {"ok": False, "msg": "You do not own this province."}
        if st["gold"][st["playerFaction"]] < cost:
            return {"ok": False, "msg": "Not enough Gold (need 45g)."}

        st["gold"][st["playerFaction"]] -= cost
        old_wall = p["wall"]
        if p["maxWall"] > 0:
            p["wall"] = min(p["maxWall"], p["wall"] + 35)
        p["unrest"] = max(0, p["unrest"] - 20)
        st["ordersLeft"] -= 1
        wall_txt = f" & repaired walls ({old_wall}->{p['wall']})" if p["maxWall"] > 0 else ""
        self.add_log(f"Pacified {p['name']} (Unrest -20){wall_txt}.", "good")
        return {"ok": True}

    def random_village_name(self, prov_id: str) -> str:
        if prov_id == "chahar":
            pool = CHAHAR_CAMPS
        elif prov_id in ("mukden", "jinzhou"):
            pool = LIAODONG_VILLAGES
        else:
            pool = HAN_VILLAGES
        return random.choice(pool)

    def launch_raid(self, from_id: str, target_id: str, raid_type: str) -> Dict[str, Any]:
        st = self.state
        if not st or st["gameOver"] or st["ordersLeft"] <= 0:
            return {"ok": False, "msg": "No orders left."}
        frm = st["provinces"].get(from_id)
        to = st["provinces"].get(target_id)
        if not frm or not to:
            return {"ok": False, "msg": "Invalid province."}
        if frm["owner"] != st["playerFaction"]:
            return {"ok": False, "msg": "Not your province."}
        if target_id not in frm["neighbors"] or to["owner"] == st["playerFaction"]:
            return {"ok": False, "msg": "Select an adjacent enemy or rebel province."}
        if total_troops(frm["troops"]) < 15:
            return {"ok": False, "msg": "Need at least 15 troops in province to send a raid party."}

        st["ordersLeft"] -= 1
        take_cav = min(frm["troops"]["cav"], 15)
        take_inf = min(frm["troops"]["inf"], 20 - take_cav)
        take_arc = min(frm["troops"]["arc"], 20 - take_cav - take_inf)
        frm["troops"]["cav"] -= take_cav
        frm["troops"]["inf"] -= take_inf
        frm["troops"]["arc"] -= take_arc

        return {
            "ok": True,
            "pendingRaid": {
                "kind": "raid",
                "raidType": raid_type,
                "atkFaction": st["playerFaction"],
                "defFaction": to["owner"],
                "fromId": frm["id"],
                "targetId": to["id"],
                "targetName": to["name"],
                "villageName": self.random_village_name(to["id"]) if raid_type == "town" else None,
                "terrain": to["terrain"],
                "raiders": {"inf": take_inf, "arc": take_arc, "cav": take_cav},
                "defenders": {
                    "inf": min(20, max(8, math.floor(to["troops"]["inf"] * 0.35))),
                    "arc": min(15, max(6, math.floor(to["troops"]["arc"] * 0.35))),
                    "cav": 0,
                },
                "rebelType": to["rebelType"] or self._rebel_type_for(to["id"]),
                "isBanditEvent": False,
            },
        }

    def apply_raid_outcome(self, report: Dict[str, Any]) -> None:
        st = self.state
        assert st is not None
        p = st["provinces"][report["targetId"]]
        frm = st["provinces"].get(report["fromId"]) if report.get("fromId") else None

        if frm and not report.get("isBanditEvent") and report.get("raidersEnd"):
            frm["troops"]["inf"] += report["raidersEnd"]["inf"]
            frm["troops"]["arc"] += report["raidersEnd"]["arc"]
            frm["troops"]["cav"] += report["raidersEnd"]["cav"]

        atk_name = (
            self._rebel_label(report["targetId"], report.get("rebelType"))
            if report["atkFaction"] == "rebel"
            else report["atkFaction"].upper()
        )
        label = (
            "SUPPLY CARAVAN RAID"
            if report["raidType"] == "caravan"
            else f"LOOT VILLAGE ({report.get('villageName') or p['name']})"
        )
        if report["success"] and report["loot"] > 0:
            if report["defFaction"] != "rebel":
                stolen = min(st["gold"][report["defFaction"]], report["loot"])
                st["gold"][report["defFaction"]] -= stolen
            if report["atkFaction"] != "rebel":
                st["gold"][report["atkFaction"]] += report["loot"]
            p["unrest"] = min(85, p["unrest"] + (14 if report["raidType"] == "town" else 8))
            st["lastFlash"] = {"provId": p["id"], "type": "raid", "timer": 18}
            self.add_log(
                f"{label} at {p['name']}! {atk_name} plundered {report['loot']}g (+unrest)!",
                "rebel" if report["atkFaction"] == "rebel" else "good",
            )
        else:
            st["lastFlash"] = {"provId": p["id"], "type": "repel", "timer": 16}
            self.add_log(f"{label} at {p['name']} was repelled by local defenders!", "battle")

    def get_march_supply_cap(self, target_id: str) -> int:
        if target_id in ("mukden", "jinzhou", "chahar"):
            return 165
        return 220

    def march_or_attack(
        self,
        from_id: str,
        to_id: str,
        sent_army: Dict[str, int],
        faction: str,
        defer_player_battle: bool = False,
    ) -> Dict[str, Any]:
        st = self.state
        assert st is not None
        frm = st["provinces"].get(from_id)
        to = st["provinces"].get(to_id)
        if not frm or not to:
            return {"ok": False, "msg": "Invalid province."}
        if frm["owner"] != faction:
            return {"ok": False, "msg": "Not your province."}
        if to_id not in frm["neighbors"]:
            return {"ok": False, "msg": "Not adjacent."}

        send = {
            "inf": min(frm["troops"]["inf"], max(0, sent_army.get("inf", 0))),
            "arc": min(frm["troops"]["arc"], max(0, sent_army.get("arc", 0))),
            "cav": min(frm["troops"]["cav"], max(0, sent_army.get("cav", 0))),
        }
        if total_troops(send) <= 0:
            return {"ok": False, "msg": "Select at least 5 troops to march."}

        if (
            faction == "ming"
            and to_id in ("jinzhou", "mukden")
            and not st["bannersRallied"]
            and st["provinces"]["mukden"]["owner"] == "qing"
        ):
            st["bannersRallied"] = True
            st["provinces"]["mukden"]["troops"]["cav"] += 45
            st["provinces"]["mukden"]["troops"]["inf"] += 25
            self.add_log(
                "EIGHT BANNERS RALLY! Qing mobilizes +45 CAV, +25 INF at Mukden to repel the Ming invasion!",
                "capital",
            )
            if st["playerFaction"] == "ming":
                st["pendingEvents"].append({
                    "title": "EIGHT BANNERS MOBILIZE!",
                    "tag": "QING COUNTER-RESPONSE",
                    "tagType": "bad",
                    "art": "edict",
                    "emotion": "shocked",
                    "body": "Your march beyond Shanhai Pass has alarmed the Qing court! The Eight Banners rally across Liaodong to defend Mukden.",
                    "effects": "Mukden receives +45 CAV, +25 INF reinforcements",
                    "choices": [{"label": "PRESS ON"}],
                })

        frm["troops"]["inf"] -= send["inf"]
        frm["troops"]["arc"] -= send["arc"]
        frm["troops"]["cav"] -= send["cav"]
        st["recentMarches"].append({"fromId": frm["id"], "toId": to["id"], "faction": faction})
        if faction == st["aiFaction"]:
            st["aiActions"].append({
                "type": "march",
                "fromId": frm["id"],
                "toId": to["id"],
                "faction": faction,
                "isAttack": to["owner"] != faction,
            })

        if to["owner"] != faction:
            sent_tot = total_troops(send)
            is_north = to_id in ("jinzhou", "mukden", "chahar")
            limit = 170 if is_north else 190
            rate = 0.5 if is_north else 0.35
            if sent_tot > limit:
                attr_loss = js_round((sent_tot - limit) * rate)
                self.apply_casualties(send, attr_loss)
                if faction == st["playerFaction"]:
                    self.add_log(
                        f"Logistics Attrition: {attr_loss} troops lost to supply strain marching toward {to['name']}.",
                        "rebel",
                    )

        if faction == st["playerFaction"]:
            st["ordersLeft"] = max(0, st["ordersLeft"] - 1)

        if to["owner"] == faction:
            to["troops"]["inf"] += send["inf"]
            to["troops"]["arc"] += send["arc"]
            to["troops"]["cav"] += send["cav"]
            self.add_log(f"{faction.upper()} marched {total_troops(send)} troops from {frm['name']} to {to['name']}.")
            return {"ok": True, "battle": None}

        involves_player = faction == st["playerFaction"] or to["owner"] == st["playerFaction"]
        if defer_player_battle and involves_player:
            return {
                "ok": True,
                "pendingBattle": {
                    "atkFaction": faction,
                    "defFaction": to["owner"],
                    "fromId": frm["id"],
                    "targetId": to["id"],
                    "targetName": to["name"],
                    "terrain": to["terrain"],
                    "atkArmy": send,
                    "defArmy": clone_troops(to["troops"]),
                    "wall": to["wall"],
                    "maxWall": to["maxWall"],
                    "rebelType": to["rebelType"] or self._rebel_type_for(to["id"]),
                    "rebelSlowdown": to["owner"] == "rebel" or self.has_rebel_neighbor(to),
                },
            }

        battle_report = self.simulate_battle(faction, to["owner"], send, to, frm)
        self.apply_battle_outcome(battle_report)
        return {"ok": True, "battle": battle_report}

    def compute_army_score(
        self,
        army: Dict[str, int],
        enemy_army: Dict[str, int],
        terrain_key: str,
        is_siege: bool,
        is_defender: bool,
    ) -> float:
        terr = TERRAIN.get(terrain_key, TERRAIN["plains"])
        e_total = max(1, total_troops(enemy_army))
        e_share = {
            "inf": enemy_army["inf"] / e_total,
            "arc": enemy_army["arc"] / e_total,
            "cav": enemy_army["cav"] / e_total,
        }

        score = 0.0
        for t_key in ("inf", "arc", "cav"):
            count = army[t_key]
            if count <= 0:
                continue
            spec = TROOPS[t_key]
            terr_mod = terr.get(f"{t_key}Mod", 1.0)
            counter_avg = (
                spec["counters"]["inf"] * e_share["inf"]
                + spec["counters"]["arc"] * e_share["arc"]
                + spec["counters"]["cav"] * e_share["cav"]
            )
            siege_mod = (spec["siegeDef"] if is_defender else spec["siegeAtk"]) if is_siege else 1.0
            score += count * (spec["def"] if is_defender else spec["atk"]) * terr_mod * counter_avg * siege_mod
        return score

    def apply_casualties(self, army: Dict[str, int], loss_count: float) -> None:
        remaining = min(total_troops(army), max(0, js_round(loss_count)))
        if remaining <= 0:
            return
        weights = {
            "inf": army["inf"] * 1.15,
            "arc": army["arc"] * 0.85,
            "cav": army["cav"] * 1.0,
        }
        w_sum = weights["inf"] + weights["arc"] + weights["cav"]
        if w_sum <= 0:
            return

        loss_inf = min(army["inf"], js_round((remaining * weights["inf"]) / w_sum))
        loss_arc = min(army["arc"], js_round((remaining * weights["arc"]) / w_sum))
        loss_cav = min(army["cav"], remaining - loss_inf - loss_arc)

        army["inf"] = max(0, army["inf"] - loss_inf)
        army["arc"] = max(0, army["arc"] - loss_arc)
        army["cav"] = max(0, army["cav"] - max(0, loss_cav))

        diff = remaining - (loss_inf + loss_arc + max(0, loss_cav))
        for k in ("inf", "cav", "arc"):
            if diff <= 0:
                break
            take = min(army[k], diff)
            army[k] -= take
            diff -= take

    def simulate_battle(
        self,
        atk_faction: str,
        def_faction: str,
        atk_army_init: Dict[str, int],
        target_prov: Dict[str, Any],
        from_prov: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        atk = clone_troops(atk_army_init)
        defn = clone_troops(target_prov["troops"])
        wall = target_prov["wall"]
        max_wall = target_prov["maxWall"]
        rebel_slowdown = def_faction == "rebel" or self.has_rebel_neighbor(target_prov)

        steps = []
        rnd = 0

        while total_troops(atk) > 0 and total_troops(defn) > 0 and rnd < 12:
            rnd += 1
            atk_score = self.compute_army_score(atk, defn, target_prov["terrain"], False, False)
            def_score = self.compute_army_score(defn, atk, target_prov["terrain"], False, True)

            rand_atk = 0.88 + random.random() * 0.24
            rand_def = 0.88 + random.random() * 0.24
            slowdown_penalty = 1.18 if rebel_slowdown else 1.0

            def_loss = max(3, js_round((atk_score * rand_atk) / 4.2))
            atk_loss = max(3, js_round(((def_score * rand_def) / 4.2) * slowdown_penalty))

            self.apply_casualties(defn, def_loss)
            self.apply_casualties(atk, atk_loss)

            atk_lbl = self._rebel_label(target_prov["id"], target_prov.get("rebelType")) if atk_faction == "rebel" else atk_faction.upper()
            def_lbl = self._rebel_label(target_prov["id"], target_prov.get("rebelType")) if def_faction == "rebel" else def_faction.upper()
            steps.append({
                "round": rnd,
                "phase": "FIELD SKIRMISH",
                "atk": clone_troops(atk),
                "def": clone_troops(defn),
                "wall": wall,
                "maxWall": max_wall,
                "text": f"Round {rnd}: Field clash! {atk_lbl} lost {atk_loss}, {def_lbl} lost {def_loss}.",
            })

        siege_triggered = False
        while total_troops(atk) > 0 and total_troops(defn) == 0 and wall > 0 and rnd < 24:
            rnd += 1
            siege_triggered = True
            wall_militia = {
                "inf": math.ceil(wall * 0.14),
                "arc": math.ceil(wall * 0.18),
                "cav": 0,
            }
            siege_power = atk["inf"] * 1.15 + atk["arc"] * 0.95 + atk["cav"] * 0.45
            wall_dmg = max(8, js_round((siege_power * (0.85 + random.random() * 0.3)) / 2.2))
            def_fire_score = self.compute_army_score(wall_militia, atk, target_prov["terrain"], True, True)
            atk_loss = max(4, js_round((def_fire_score * (0.9 + random.random() * 0.25)) / 3.4))

            wall = max(0, wall - wall_dmg)
            self.apply_casualties(atk, atk_loss)

            steps.append({
                "round": rnd,
                "phase": "SIEGE LAYER",
                "atk": clone_troops(atk),
                "def": {"inf": 0, "arc": 0, "cav": 0},
                "wall": wall,
                "maxWall": max_wall,
                "text": f"Siege {rnd}: Storming {target_prov['name']} walls! Wall -{wall_dmg} ({wall} left), Attackers lost {atk_loss}.",
            })

        attacker_won = total_troops(atk) > 0 and total_troops(defn) == 0 and wall <= 0

        return {
            "atkFaction": atk_faction,
            "defFaction": def_faction,
            "fromId": from_prov["id"] if from_prov else None,
            "targetId": target_prov["id"],
            "targetName": target_prov["name"],
            "terrain": target_prov["terrain"],
            "atkStart": clone_troops(atk_army_init),
            "defStart": clone_troops(target_prov["troops"]),
            "wallStart": target_prov["wall"],
            "maxWall": max_wall,
            "atkEnd": atk,
            "defEnd": defn,
            "wallEnd": wall,
            "siegeTriggered": siege_triggered,
            "attackerWon": attacker_won,
            "steps": steps,
        }

    def apply_battle_outcome(self, report: Dict[str, Any]) -> None:
        st = self.state
        assert st is not None
        p = st["provinces"][report["targetId"]]
        prev_owner = p["owner"]

        if p["id"] == "chahar" and report["atkFaction"] == "ming":
            if not report.get("isChaharSecondWave") and report["attackerWon"]:
                p["owner"] = "rebel"
                p["rebelType"] = "mongol"
                p["chaharCooldown"] = 6
                p["chaharStubborn"] = random.random() < 0.45
                p["troops"] = {"inf": 60, "arc": 100, "cav": 220}
                p["wall"] = 0
                st["lastFlash"] = {"provId": "chahar", "type": "rebel", "timer": 24}
                self.add_log(
                    "MONGOL SECOND WAVE! Ming's advance into Chahar triggers a massive Mongol horde counter-offensive!",
                    "rebel",
                )

                if st["playerFaction"] == "ming":
                    report["followUpBattle"] = {
                        "atkFaction": "ming",
                        "defFaction": "rebel",
                        "fromId": report.get("fromId"),
                        "targetId": "chahar",
                        "targetName": "Chahar (Mongol 2nd Wave)",
                        "terrain": "steppe",
                        "atkArmy": clone_troops(report["atkEnd"]),
                        "defArmy": clone_troops(p["troops"]),
                        "wall": 0,
                        "maxWall": 0,
                        "rebelType": "mongol",
                        "rebelSlowdown": True,
                        "isChaharSecondWave": True,
                    }
                else:
                    wave2 = self.simulate_battle("ming", "rebel", report["atkEnd"], p, None)
                    wave2["isChaharSecondWave"] = True
                    self.apply_battle_outcome(wave2)
                return

            if not report.get("isChaharSecondWave"):
                prev_name = "MONGOLIAN TRIBES" if prev_owner == "rebel" else prev_owner.upper()
                p["owner"] = prev_owner
                p["rebelType"] = "mongol" if prev_owner == "rebel" else None
                p["troops"] = clone_troops(report["defEnd"])
                st["lastFlash"] = {"provId": "chahar", "type": "repel", "timer": 18}
                self.add_log(f"Chahar held ({prev_name})! Ming's assault was repelled.", "battle")
                return

            p["owner"] = "rebel"
            p["rebelType"] = "mongol"
            p["chaharCooldown"] = 6
            p["chaharStubborn"] = random.random() < 0.45
            p["troops"] = {"inf": 10, "arc": 20, "cav": 35}
            st["lastFlash"] = {"provId": "chahar", "type": "rebel", "timer": 22}
            if not report["attackerWon"]:
                self.add_log("MING DEFEATED BY MONGOL 2ND WAVE! Ming cannot control Chahar.", "rebel")
            else:
                self.add_log(
                    "Though Ming fought bravely, fresh Mongol tribes reclaim Chahar—only Qing or Mongols can hold the steppe!",
                    "rebel",
                )
            if st["playerFaction"] == "ming":
                body_txt = (
                    "Even after breaking the main horde, Ming armies cannot maneuver or sustain supply lines across the open steppe. Following Ming frontier policy, your forces withdraw behind the Great Wall and leave Inner Mongolia to local Mongol rulers—only Qing (by steppe alliance) or Mongolian banners can hold Chahar."
                    if report["attackerWon"]
                    else "Your expeditionary force was shattered by the Mongol second wave! Ming armies cannot maneuver or sustain supply lines across the open steppe, so your forces withdraw behind the Great Wall and leave the grasslands to local Mongol rulers. Only Qing (by steppe alliance) or Mongolian banners can hold Chahar."
                )
                emo = "confused" if report["attackerWon"] else "crying"
                choice_lbl = "RETREAT SOUTH"
            else:
                body_txt = (
                    "Even after breaking the main horde, Ming armies cannot maneuver or sustain supply lines across the open steppe. Following Ming frontier policy, Ming forces withdrew behind the Great Wall and left Inner Mongolia to local Mongol rulers—only Qing (by steppe alliance) or Mongolian banners can hold Chahar."
                    if report["attackerWon"]
                    else "Ming's expeditionary force was shattered by the Mongol second wave! Ming armies cannot maneuver or sustain supply lines across the open steppe, forcing them to withdraw behind the Great Wall and leave the grasslands to local Mongol rulers. Only Qing (by steppe alliance) or Mongolian banners can hold Chahar."
                )
                emo = "happy"
                choice_lbl = "UNDERSTOOD"
            st["pendingEvents"].append({
                "title": "WHY MING CANNOT HOLD CHAHAR",
                "tag": "STEPPE RESISTANCE",
                "tagType": "rebel",
                "art": "mongol",
                "portrait": "rebel_mongol",
                "emotion": emo,
                "body": body_txt,
                "effects": "Chahar remains under MONGOLIAN TRIBES control",
                "choices": [{"label": choice_lbl}],
            })
            return

        if report["attackerWon"]:
            prev_rebel_type = p.get("rebelType")
            p["owner"] = report["atkFaction"]
            p["rebelType"] = self._rebel_type_for(p["id"], report.get("rebelType")) if report["atkFaction"] == "rebel" else None
            p["troops"] = clone_troops(report["atkEnd"])
            p["wall"] = max(20, math.floor(p["maxWall"] * 0.35)) if p["maxWall"] > 0 else 0
            p["unrest"] = min(55, p["unrest"] + 15)
            st["lastFlash"] = {"provId": p["id"], "type": "capture", "timer": 18}

            prev_name = self._rebel_label(p["id"], prev_rebel_type) if prev_owner == "rebel" else prev_owner.upper()
            atk_name = self._rebel_label(p["id"], p.get("rebelType")) if report["atkFaction"] == "rebel" else report["atkFaction"].upper()
            self.add_log(
                f"{atk_name} captured {p['name']} from {prev_name}! ({total_troops(p['troops'])} troops remain)",
                "rebel" if report["atkFaction"] == "rebel" else "battle",
            )
            self.check_capital_consequences(p["id"], prev_owner, report["atkFaction"])
        else:
            p["troops"] = clone_troops(report["defEnd"])
            p["wall"] = report["wallEnd"]
            st["lastFlash"] = {"provId": p["id"], "type": "repel", "timer": 18}
            siege_str = " at the city walls" if report.get("siegeTriggered") else ""
            self.add_log(
                f"{p['name']} held! {report['atkFaction'].upper()} assault repelled{siege_str}.",
                "battle",
            )

    def check_capital_consequences(self, captured_id: str, old_owner: str, new_owner: str) -> None:
        st = self.state
        assert st is not None
        if old_owner == "ming" and captured_id == st["capitals"]["ming"]:
            if st["capitals"]["ming"] == "beijing" and st["provinces"]["nanjing"]["owner"] == "ming":
                st["capitals"]["ming"] = "nanjing"
                st["mingRelocated"] = True
                nj = st["provinces"]["nanjing"]
                nj["troops"]["inf"] += 45
                nj["troops"]["arc"] += 35
                nj["troops"]["cav"] += 15
                nj["wall"] = nj["maxWall"]
                self.add_log(
                    "BEIJING HAS FALLEN! The Ming Court flees south and proclaims NANJING as its new Imperial Capital!",
                    "capital",
                )
                st["timeline"].append(
                    f"{SEASONS[st['seasonIdx']]} {st['year']}: Beijing fell! Ming court relocated to Nanjing."
                )
                is_qing_player = st["playerFaction"] == "qing"
                st["pendingEvents"].append({
                    "title": "BEIJING CAPTURED! MING FLEES SOUTH" if is_qing_player else "THE COURT FLEES SOUTH!",
                    "tag": "GREAT TRIUMPH" if is_qing_player else "IMPERIAL CRISIS",
                    "tagType": "good" if is_qing_player else "bad",
                    "art": "capital",
                    "emotion": "excited" if is_qing_player else "crying",
                    "body": (
                        "Rebels have seized Beijing! Yet Ming loyalists escape south across the Yangtze, proclaiming Nanjing as their new Imperial Capital."
                        if (is_qing_player and new_owner == "rebel")
                        else (
                            "The Eight Banners have taken Beijing! Yet Ming loyalists escape south across the Yangtze, proclaiming Nanjing as their new Imperial Capital."
                            if is_qing_player
                            else "Beijing has fallen! Ming loyalists escort the imperial seal south across the Yangtze, proclaiming Nanjing as the new Imperial Capital."
                        )
                    ),
                    "effects": "Ming Capital -> Nanjing (+45 INF, +35 ARC, +15 CAV & full walls)",
                    "choices": [{"label": "MARCH ON NANJING!" if is_qing_player else "LONG LIVE THE DYNASTY"}],
                })
            else:
                st["gameOver"] = {
                    "winner": "ming_collapse" if new_owner == "rebel" else new_owner,
                    "reason": f"{st['provinces'][captured_id]['name']}, the final Ming Capital, has fallen!",
                }
                self.add_log(f"VICTORY FOR {new_owner.upper()}! The Ming Dynasty has fallen.", "capital")
                return

        if old_owner == "qing" and captured_id == st["capitals"]["qing"]:
            if st["capitals"]["qing"] == "mukden" and st["provinces"]["beijing"]["owner"] == "qing":
                st["capitals"]["qing"] = "beijing"
                st["qingRelocated"] = True
                bj = st["provinces"]["beijing"]
                bj["troops"]["cav"] += 45
                bj["troops"]["inf"] += 30
                bj["troops"]["arc"] += 20
                bj["wall"] = bj["maxWall"]
                is_wild_manchu = new_owner == "rebel"
                self.add_log(
                    "MUKDEN HAS FALLEN! The Qing Court relocates its Imperial Capital to BEIJING!",
                    "capital",
                )
                st["timeline"].append(
                    f"{SEASONS[st['seasonIdx']]} {st['year']}: Mukden fell! Qing court relocated to Beijing."
                )
                is_qing_player = st["playerFaction"] == "qing"
                st["pendingEvents"].append({
                    "title": "THE COURT MOVES TO BEIJING!" if is_qing_player else "MUKDEN FALLS! QING RELOCATES",
                    "tag": "IMPERIAL CRISIS" if is_qing_player else "NORTHERN TURNING POINT",
                    "tagType": "bad" if is_qing_player else "good",
                    "art": "capital",
                    "emotion": "shocked" if is_qing_player else "excited",
                    "body": (
                        "Wild Manchu tribes have seized Mukden! Yet the Eight Banners hold Beijing, and the Qing court proclaims Beijing its new Imperial Capital."
                        if (is_qing_player and is_wild_manchu)
                        else (
                            "Mukden has fallen! Yet the Eight Banners hold Beijing, and the Qing court proclaims Beijing its new Imperial Capital."
                            if is_qing_player
                            else (
                                "Wild Manchu tribes have seized Mukden! Yet Qing banners still hold Beijing and relocate their Imperial Capital south of the Wall."
                                if is_wild_manchu
                                else "We have taken Mukden! Yet Qing banners still hold Beijing and proclaim it their new Imperial Capital."
                            )
                        )
                    ),
                    "effects": "Qing Capital -> Beijing (+45 CAV, +30 INF, +20 ARC & full walls)",
                    "choices": [{"label": "DEFEND BEIJING!" if is_qing_player else "RETAKE BEIJING!"}],
                })
            else:
                st["gameOver"] = {
                    "winner": "qing_collapse" if new_owner == "rebel" else new_owner,
                    "reason": f"{st['provinces'][captured_id]['name']}, the final Qing Capital, has fallen!",
                }
                self.add_log(f"VICTORY FOR {new_owner.upper()}! The Qing Dynasty has fallen.", "capital")
                return

        if len(self.get_faction_provinces("ming")) == 0:
            st["gameOver"] = {"winner": "qing", "reason": "All Ming provinces have been conquered!"}
        elif len(self.get_faction_provinces("qing")) == 0:
            st["gameOver"] = {"winner": "ming", "reason": "All Qing provinces have been conquered!"}

    def end_turn(self) -> List[Dict[str, Any]]:
        st = self.state
        if not st or st["gameOver"]:
            return []
        ai_battles = self.run_ai_turn()
        if st["gameOver"]:
            return ai_battles

        event_battles = self.run_random_rebel_and_bandit_events()
        self.roll_historical_milestones()
        self.roll_imperial_event()
        self.advance_calendar_and_economy()

        return [*ai_battles, *event_battles]

    def advance_calendar_and_economy(self) -> None:
        st = self.state
        assert st is not None
        st["turn"] += 1
        st["seasonIdx"] = (st["seasonIdx"] + 1) % 2
        if st["seasonIdx"] == 0:
            st["year"] += 1

        for fac in ("qing", "ming"):
            provs = self.get_faction_provinces(fac)
            gross = sum(self.get_effective_income(p) for p in provs)
            troops = self.get_faction_troop_count(fac)
            upkeep_rate = 0.28 if fac == "ming" else 0.18
            upkeep = math.floor(troops * upkeep_rate)
            net = max(25, math.floor(gross * 0.56) - upkeep) if fac == "ming" else max(45, gross - upkeep)
            st["gold"][fac] += net
            for p in provs:
                if p["maxWall"] > 0 and p["wall"] < p["maxWall"] and not self.has_rebel_neighbor(p):
                    p["wall"] = min(p["maxWall"], p["wall"] + 5)
                if self.has_rebel_neighbor(p):
                    p["unrest"] = min(85, p["unrest"] + 5)
                if total_troops(p["troops"]) < 20:
                    p["unrest"] = min(85, p["unrest"] + 10)

        st["ordersLeft"] = 3
        p_provs = self.get_faction_provinces(st["playerFaction"])
        p_gross = sum(self.get_effective_income(p) for p in p_provs)
        p_rate = 0.28 if st["playerFaction"] == "ming" else 0.18
        p_upkeep = math.floor(self.get_faction_troop_count(st["playerFaction"]) * p_rate)
        p_net = (
            max(25, math.floor(p_gross * 0.56) - p_upkeep)
            if st["playerFaction"] == "ming"
            else max(45, p_gross - p_upkeep)
        )
        self.add_log(
            f"Turn {st['turn']} ({SEASONS[st['seasonIdx']]} {st['year']}): Net tax +{p_net}g (after {p_upkeep}g troop upkeep)."
        )
        self.save_to_slot("autosave")

    def run_ai_turn(self) -> List[Dict[str, Any]]:
        st = self.state
        assert st is not None
        ai = st["aiFaction"]
        battles: List[Dict[str, Any]] = []
        ai_orders = 3

        ai_provs = self.get_faction_provinces(ai)
        if not ai_provs:
            return battles

        for _ in range(2):
            if ai_orders <= 0:
                break
            cap_prov = st["provinces"][st["capitals"][ai]]
            enemy_cap_id = st["capitals"]["ming" if ai == "qing" else "qing"]
            frontline = [
                p for p in ai_provs
                if any(st["provinces"][nid]["owner"] != ai for nid in p["neighbors"])
            ]

            def sort_key(p: Dict[str, Any]):
                cap_adj = 1 if (ai == "qing" and len(ai_provs) >= 6 and enemy_cap_id in p["neighbors"]) else 0
                return (cap_adj, total_troops(p["troops"]))

            frontline.sort(key=sort_key, reverse=True)
            recruit_target = frontline[0] if frontline else cap_prov
            if cap_prov and total_troops(cap_prov["troops"]) < 110:
                recruit_target = cap_prov
            if not recruit_target:
                break

            if ai == "qing":
                want_type = "cav" if random.random() < 0.55 else "inf"
            else:
                want_type = "inf" if random.random() < 0.5 else "arc"
            spec = TROOPS[want_type]
            if st["gold"][ai] >= spec["cost"]:
                st["gold"][ai] -= spec["cost"]
                recruit_target["troops"][want_type] += spec["batch"]
                st["aiActions"].append({
                    "type": "recruit",
                    "provId": recruit_target["id"],
                    "label": f"+{spec['batch']} {spec['short']}",
                    "desc": f"{ai.upper()} recruited +{spec['batch']} {spec['name']} at {recruit_target['name']}",
                })
                self.add_log(f"{ai.upper()} recruited +{spec['batch']} {spec['name']} at {recruit_target['name']}.")
                ai_orders -= 1
            else:
                break

        unstable = next((p for p in ai_provs if p["unrest"] >= 45), None)
        if unstable and ai_orders > 0 and st["gold"][ai] >= 45:
            st["gold"][ai] -= 45
            unstable["unrest"] = max(0, unstable["unrest"] - 20)
            if unstable["maxWall"] > 0:
                unstable["wall"] = min(unstable["maxWall"], unstable["wall"] + 30)
            st["aiActions"].append({
                "type": "fortify",
                "provId": unstable["id"],
                "label": "FORTIFIED!",
                "desc": f"{ai.upper()} pacified & repaired walls at {unstable['name']}",
            })
            self.add_log(f"{ai.upper()} pacified & repaired walls at {unstable['name']}.")
            ai_orders -= 1

        attacked_targets = set()
        while ai_orders > 0:
            best_move = None
            best_score = -999

            for p in ai_provs:
                my_total = total_troops(p["troops"])
                if my_total < 45:
                    continue

                for nid in p["neighbors"]:
                    if nid in attacked_targets:
                        continue
                    target = st["provinces"][nid]
                    if target["owner"] == ai:
                        continue
                    if (
                        target["id"] == "chahar"
                        and target["owner"] == "rebel"
                        and (target.get("chaharCooldown", 0) > 0 or (target.get("chaharStubborn") and random.random() < 0.75))
                    ):
                        continue

                    is_enemy_cap = target["id"] == st["capitals"]["ming" if ai == "qing" else "qing"]
                    qing_push = ai == "qing" and len(ai_provs) >= 6
                    keep_frac = 0.88 if is_enemy_cap else (0.55 if p["id"] == st["capitals"][ai] else 0.78)
                    cap = self.get_march_supply_cap(nid)
                    send = {
                        "inf": math.floor(p["troops"]["inf"] * keep_frac),
                        "arc": math.floor(p["troops"]["arc"] * keep_frac),
                        "cav": math.floor(p["troops"]["cav"] * keep_frac),
                    }
                    s_tot = total_troops(send)
                    if s_tot > cap:
                        ratio = cap / s_tot
                        send = {
                            "inf": math.floor(send["inf"] * ratio),
                            "arc": math.floor(send["arc"] * ratio),
                            "cav": math.floor(send["cav"] * ratio),
                        }
                    send_count = total_troops(send)
                    def_power = total_troops(target["troops"]) + math.ceil(target["wall"] * 0.35)
                    advantage = send_count - def_power

                    if advantage > 6 or (is_enemy_cap and send_count >= 115 and advantage > (-70 if qing_push else -45)):
                        priority = advantage
                        if is_enemy_cap:
                            priority += 140 if qing_push else 55
                        if target["id"] == "chahar" and target["owner"] == "rebel":
                            priority -= 65
                        elif target["owner"] == "rebel":
                            priority += 10
                        if priority > best_score:
                            best_score = priority
                            best_move = {"from": p["id"], "to": nid, "send": send}

            if best_move:
                res = self.march_or_attack(best_move["from"], best_move["to"], best_move["send"], ai, True)
                if res.get("pendingBattle"):
                    battles.append(res["pendingBattle"])
                    attacked_targets.add(best_move["to"])
                elif res.get("battle"):
                    battles.append(res["battle"])
                ai_orders -= 1
                if st["gameOver"]:
                    break
            else:
                raid_origin = next(
                    (
                        p for p in ai_provs
                        if total_troops(p["troops"]) >= 35
                        and any(st["provinces"][nid]["owner"] == st["playerFaction"] for nid in p["neighbors"])
                    ),
                    None,
                )
                if raid_origin and random.random() < 0.45:
                    target_id = next(
                        nid for nid in raid_origin["neighbors"]
                        if st["provinces"][nid]["owner"] == st["playerFaction"]
                    )
                    target = st["provinces"][target_id]
                    raid_type = "caravan" if random.random() < 0.5 else "town"
                    take_cav = min(raid_origin["troops"]["cav"], 15)
                    take_inf = min(raid_origin["troops"]["inf"], 20 - take_cav)
                    take_arc = min(raid_origin["troops"]["arc"], 20 - take_cav - take_inf)
                    raid_origin["troops"]["cav"] -= take_cav
                    raid_origin["troops"]["inf"] -= take_inf
                    raid_origin["troops"]["arc"] -= take_arc
                    v_name = self.random_village_name(target["id"]) if raid_type == "town" else None
                    st["aiActions"].append({
                        "type": "raid",
                        "fromId": raid_origin["id"],
                        "toId": target["id"],
                        "faction": ai,
                        "desc": (
                            f"{ai.upper()} ambushes {target['name']}'s supply caravan!"
                            if raid_type == "caravan"
                            else f"{ai.upper()} raids {v_name} ({target['name']})!"
                        ),
                    })
                    battles.append({
                        "kind": "raid",
                        "raidType": raid_type,
                        "atkFaction": ai,
                        "defFaction": st["playerFaction"],
                        "fromId": raid_origin["id"],
                        "targetId": target["id"],
                        "targetName": target["name"],
                        "villageName": v_name,
                        "terrain": target["terrain"],
                        "raiders": {"inf": take_inf, "arc": take_arc, "cav": take_cav},
                        "defenders": {
                            "inf": min(20, max(8, math.floor(target["troops"]["inf"] * 0.35))),
                            "arc": min(15, max(6, math.floor(target["troops"]["arc"] * 0.35))),
                            "cav": 0,
                        },
                        "rebelType": None,
                        "isBanditEvent": False,
                    })
                    ai_orders -= 1
                    continue

                cap_id = st["capitals"][st["playerFaction"]]
                front_list = [
                    p for p in ai_provs
                    if any(st["provinces"][nid]["owner"] != ai for nid in p["neighbors"])
                ]
                front_list.sort(
                    key=lambda p: (1 if cap_id in p["neighbors"] else 0, total_troops(p["troops"])),
                    reverse=True,
                )
                spearhead = front_list[0] if front_list else None
                if spearhead and total_troops(spearhead["troops"]) < 195:
                    donor = next(
                        (
                            p for p in ai_provs
                            if p["id"] != spearhead["id"]
                            and spearhead["id"] in p["neighbors"]
                            and total_troops(p["troops"]) >= (130 if p["id"] == st["capitals"][ai] else 75)
                        ),
                        None,
                    )
                    if donor:
                        frac = 0.35 if donor["id"] == st["capitals"][ai] else 0.6
                        self.march_or_attack(
                            donor["id"],
                            spearhead["id"],
                            {
                                "inf": math.floor(donor["troops"]["inf"] * frac),
                                "arc": math.floor(donor["troops"]["arc"] * frac),
                                "cav": math.floor(donor["troops"]["cav"] * frac),
                            },
                            ai,
                        )
                break

        return battles

    def run_random_rebel_and_bandit_events(self) -> List[Dict[str, Any]]:
        st = self.state
        assert st is not None
        event_battles: List[Dict[str, Any]] = []

        bj = st["provinces"].get("beijing")
        if bj and bj["owner"] == "ming" and total_troops(bj["troops"]) < 20 and random.random() < 0.65:
            bj["unrest"] = min(85, bj["unrest"] + 20)
            bj["wall"] = max(0, bj["wall"] - 25)
            self.add_log(
                "LI ZICHENG THREATENS BEIJING! Leaving the capital undefended sparks riots (-25 Wall, +20% Unrest)!",
                "rebel",
            )
            if st["playerFaction"] == "ming":
                st["pendingEvents"].append({
                    "title": "LI ZICHENG THREATENS BEIJING!",
                    "tag": "CAPITAL UNDEFENDED",
                    "tagType": "rebel",
                    "art": "rebel",
                    "portrait": "rebel_chinese",
                    "body": "With Beijing stripped of its garrison, Li Zicheng's rebel scouts incite riots at the capital gates! Keep at least 20 troops in Beijing.",
                    "effects": "Beijing: -25 Wall • +20% Unrest",
                    "choices": [{"label": "RETURN TO DEFEND"}],
                })

        candidates = [
            p for p in st["provinces"].values()
            if p["owner"] != "rebel"
            and not (p["id"] == "chahar" and st["year"] < 1638)
        ]

        rebel_provs = self.get_faction_provinces("rebel")
        for rp in rebel_provs:
            if rp.get("chaharCooldown", 0) > 0:
                rp["chaharCooldown"] -= 1
            # Rebels spread unrest to adjacent Ming/Qing provinces and muster light garrisons
            for nid in rp["neighbors"]:
                nb = st["provinces"][nid]
                if nb["owner"] != "rebel":
                    nb["unrest"] = min(85, nb["unrest"] + 3)
            if total_troops(rp["troops"]) < 90:
                rtype = rp.get("rebelType") or self._rebel_type_for(rp["id"])
                if rtype in ("mongol", "wild_manchu"):
                    rp["troops"]["cav"] += 5
                    rp["troops"]["arc"] += 4
                else:
                    rp["troops"]["inf"] += 5
                    rp["troops"]["arc"] += 4

        rebel_count = len(rebel_provs)

        # Active rebel marches: rebels can raid/attack weak adjacent provinces (including capitals!)
        rebel_moves_left = 2 if rebel_count >= 3 else (1 if rebel_count >= 1 else 0)
        rebel_attacked = set()
        for rp in sorted(rebel_provs, key=lambda x: total_troops(x["troops"]), reverse=True):
            if rebel_moves_left <= 0 or st["gameOver"]:
                break
            if rp["id"] == "chahar" and rp.get("chaharCooldown", 0) > 0:
                continue
            rtot = total_troops(rp["troops"])
            if rtot < 45:
                continue
            best_target = None
            best_adv = -999
            for nid in rp["neighbors"]:
                if nid in rebel_attacked:
                    continue
                nb = st["provinces"][nid]
                if nb["owner"] == "rebel":
                    continue
                send_tot = rtot - 25
                def_pow = total_troops(nb["troops"]) + math.ceil(nb["wall"] * 0.35)
                adv = send_tot - def_pow
                if adv > 6 and adv > best_adv:
                    best_adv = adv
                    best_target = nb
            if best_target:
                send_frac = (rtot - 25) / max(1, rtot)
                send = {
                    "inf": math.floor(rp["troops"]["inf"] * send_frac),
                    "arc": math.floor(rp["troops"]["arc"] * send_frac),
                    "cav": math.floor(rp["troops"]["cav"] * send_frac),
                }
                if total_troops(send) > 0:
                    res = self.march_or_attack(rp["id"], best_target["id"], send, "rebel", True)
                    if res.get("pendingBattle"):
                        event_battles.append(res["pendingBattle"])
                    rebel_attacked.add(best_target["id"])
                    rebel_moves_left -= 1

        if st["gameOver"]:
            return event_battles

        rebel_provs = self.get_faction_provinces("rebel")
        rebel_count = len(rebel_provs)

        if rebel_count > 0 and random.random() < 0.22:
            eligible = [
                rp for rp in rebel_provs
                if not (rp["id"] == "chahar" and (rp.get("chaharCooldown", 0) > 0 or rp.get("chaharStubborn")))
            ]
            if eligible:
                defector = random.choice(eligible)
                is_mongol_defector = defector["id"] == "chahar" or defector.get("rebelType") == "mongol"
                is_manchu_defector = defector["id"] == "mukden" or defector.get("rebelType") == "wild_manchu"
                if not is_mongol_defector or random.random() < 0.25:
                    new_owner = (
                        "qing"
                        if (is_mongol_defector or (is_manchu_defector and random.random() < 0.75))
                        else ("qing" if random.random() < (0.62 if st["year"] >= 1642 else 0.45) else "ming")
                    )
                    defector["owner"] = new_owner
                    defector["rebelType"] = None
                    defector["chaharCooldown"] = 0
                    defector["unrest"] = 20
                    defector["troops"] = (
                        {"inf": 15, "arc": 20, "cav": 35}
                        if (is_mongol_defector or is_manchu_defector)
                        else {"inf": 25, "arc": 20, "cav": 10}
                    )
                    st["lastFlash"] = {"provId": defector["id"], "type": "capture", "timer": 22}
                    msg = (
                        f"MONGOL ALLIANCE! Chahar banners submit to {new_owner.upper()}!"
                        if is_mongol_defector
                        else (
                            f"TRIBAL SUBMISSION! Wild Manchu tribes at {defector['name']} pledge fealty to {new_owner.upper()}!"
                            if is_manchu_defector
                            else f"REBELS SWITCH SIDES! Rebel forces in {defector['name']} defect to {new_owner.upper()}!"
                        )
                    )
                    self.add_log(msg, "good" if new_owner == st["playerFaction"] else "battle")
                    st["timeline"].append(
                        f"{SEASONS[st['seasonIdx']]} {st['year']}: {defector['name']} {'banners' if is_mongol_defector else ('tribes' if is_manchu_defector else 'rebels')} switched sides to {new_owner.upper()}."
                    )
                    st["pendingEvents"].append({
                        "title": (
                            "CHAHAR BANNERS SUBMIT TO QING!"
                            if is_mongol_defector
                            else (
                                f"WILD MANCHU TRIBES SUBMIT AT {defector['name'].upper()}!"
                                if is_manchu_defector
                                else f"REBELS IN {defector['name'].upper()} SWITCH SIDES!"
                            )
                        ),
                        "tag": "DEFECTION",
                        "tagType": "good" if new_owner == st["playerFaction"] else "bad",
                        "art": "mongol" if is_mongol_defector else "defection",
                        "emotion": "excited" if new_owner == st["playerFaction"] else "shocked",
                        "body": (
                            f"Recognizing Qing's steppe mandate, Chahar's Mongol leaders pledge loyalty to {new_owner.upper()}."
                            if is_mongol_defector
                            else (
                                f"Wild Manchu chieftains at {defector['name']} lay down their arms and join {new_owner.upper()}."
                                if is_manchu_defector
                                else f"Tired of endless chaos, the rebel garrison in {defector['name']} accepts terms and defects to {new_owner.upper()}!"
                            )
                        ),
                        "effects": f"{defector['name']} flips to {new_owner.upper()}",
                        "choices": [{"label": "WELCOME THEM" if new_owner == st["playerFaction"] else "TROUBLING NEWS"}],
                    })

        critical = [
            p for p in candidates
            if p["unrest"] >= 75 and total_troops(p["troops"]) < 25
        ]
        chosen = None
        if critical:
            critical.sort(key=lambda a: a["unrest"] - total_troops(a["troops"]) * 0.25, reverse=True)
            top_c = critical[0]
            crit_chance = 1.0 if (top_c["unrest"] >= 80 and total_troops(top_c["troops"]) == 0) else 0.75
            if random.random() < crit_chance:
                chosen = top_c

        if not chosen:
            uprising_chance = 0.45 if rebel_count == 0 else (0.30 if rebel_count < 3 else 0.22)
            if candidates and random.random() < uprising_chance:
                candidates.sort(key=lambda a: a["unrest"] - total_troops(a["troops"]) * 0.25, reverse=True)
                pool = candidates[: min(3, len(candidates))]
                chosen = pool[0] if (len(pool) == 1 or random.random() < 0.6) else random.choice(pool)

        if chosen:
            is_cap_target = chosen["id"] in (st["capitals"]["ming"], st["capitals"]["qing"])
            cap_vulnerable = chosen["unrest"] >= 55 or (chosen["unrest"] >= 40 and total_troops(chosen["troops"]) < 25)
            can_flip = cap_vulnerable if is_cap_target else (chosen["unrest"] >= 20 or random.random() < 0.35)

            if can_flip:
                old_owner = chosen["owner"]
                is_mongol = chosen["id"] == "chahar"
                is_wild_manchu = chosen["id"] == "mukden"
                chosen["owner"] = "rebel"
                chosen["rebelType"] = self._rebel_type_for(chosen["id"])
                if is_mongol:
                    chosen["chaharCooldown"] = 6
                    chosen["chaharStubborn"] = random.random() < 0.45
                chosen["troops"] = (
                    {"inf": 15, "arc": 20 + random.randint(0, 14), "cav": 35 + random.randint(0, 19)}
                    if (is_mongol or is_wild_manchu)
                    else {"inf": 35 + random.randint(0, 19), "arc": 25 + random.randint(0, 14), "cav": 10}
                )
                chosen["unrest"] = 50
                st["lastFlash"] = {"provId": chosen["id"], "type": "rebel", "timer": 24}
                self.add_log(
                    (
                        f"CHAHAR TRIBES BREAK AWAY! Steppe horsemen raise the Blue Banner against {old_owner.upper()}!"
                        if is_mongol
                        else (
                            f"WILD MANCHU UPRISING! Jurchen tribesmen seize {chosen['name']} from {old_owner.upper()}!"
                            if is_wild_manchu
                            else f"REBEL UPRISING! Peasant & bandit forces seize {chosen['name']} from {old_owner.upper()}! Both empires are slowed in the region."
                        )
                    ),
                    "rebel",
                )
                st["pendingEvents"].append({
                    "title": (
                        "CHAHAR TRIBES BREAK AWAY!"
                        if is_mongol
                        else (
                            f"WILD MANCHU TRIBES SEIZE {chosen['name'].upper()}!"
                            if is_wild_manchu
                            else f"REBEL UPRISING IN {chosen['name'].upper()}!"
                        )
                    ),
                    "tag": "MONGOLIAN TRIBES" if is_mongol else ("WILD MANCHU TRIBES" if is_wild_manchu else "REBELLION"),
                    "tagType": "rebel",
                    "art": "mongol" if is_mongol else "rebel",
                    "portrait": "rebel_mongol" if is_mongol else ("rebel_manchu" if is_wild_manchu else "rebel_chinese"),
                    "emotion": "angry",
                    "body": (
                        f"Steppe horsemen in Chahar have raised the Blue Banner against {old_owner.upper()}, disrupting northern routes."
                        if is_mongol
                        else (
                            f"Wild Manchu tribesmen from the northern forests have seized {chosen['name']} from {old_owner.upper()}!"
                            if is_wild_manchu
                            else f"Starving peasants and outlaw bands have seized {chosen['name']} from {old_owner.upper()}! Neighboring trade slows by 20%."
                        )
                    ),
                    "effects": f"{chosen['name']} flipped to {self._rebel_label(chosen['id'], chosen['rebelType'])}",
                    "choices": [{"label": "ACKNOWLEDGE"}],
                })
                if is_cap_target:
                    self.check_capital_consequences(chosen["id"], old_owner, "rebel")

        raid_targets = [p for p in st["provinces"].values() if p["owner"] != "rebel"]
        if raid_targets and random.random() < 0.72:
            target = random.choice(raid_targets)
            owner = target["owner"]
            rtype_raid = self._rebel_type_for(target["id"])
            if owner == st["playerFaction"]:
                raid_type = "caravan" if random.random() < 0.5 else "town"
                event_battles.append({
                    "kind": "raid",
                    "raidType": raid_type,
                    "atkFaction": "rebel",
                    "defFaction": owner,
                    "fromId": None,
                    "targetId": target["id"],
                    "targetName": target["name"],
                    "villageName": self.random_village_name(target["id"]) if raid_type == "town" else None,
                    "terrain": target["terrain"],
                    "raiders": {"inf": 10, "arc": 5, "cav": 10},
                    "defenders": {
                        "inf": min(18, max(8, math.floor(target["troops"]["inf"] * 0.4))),
                        "arc": min(12, max(5, math.floor(target["troops"]["arc"] * 0.4))),
                        "cav": 0,
                    },
                    "rebelType": rtype_raid,
                    "isBanditEvent": True,
                })
            elif random.random() < 0.5 and total_troops(target["troops"]) > 0:
                bandit_size = 15 + random.randint(0, 19)
                loss = min(total_troops(target["troops"]), math.floor(bandit_size * 0.45))
                self.apply_casualties(target["troops"], loss)
                target["unrest"] = min(85, target["unrest"] + 8)
                st["lastFlash"] = {"provId": target["id"], "type": "raid", "timer": 18}
                raider_label = "Steppe riders" if rtype_raid == "mongol" else ("Wild Manchu raiders" if rtype_raid == "wild_manchu" else "Outlaws")
                tag_lbl = "STEPPE RAID!" if rtype_raid == "mongol" else ("WILD MANCHU RAID!" if rtype_raid == "wild_manchu" else "BANDIT RAID!")
                self.add_log(
                    f"{tag_lbl} {raider_label} ambushed {target['name']} ({owner.upper()}), inflicting {loss} casualties and +8 unrest!",
                    "rebel",
                )
            else:
                stolen = min(st["gold"][owner], 18 + random.randint(0, 17))
                st["gold"][owner] -= stolen
                target["unrest"] = min(85, target["unrest"] + 10)
                st["lastFlash"] = {"provId": target["id"], "type": "raid", "timer": 18}
                loot_label = "Steppe raiders" if rtype_raid == "mongol" else ("Wild Manchu raiders" if rtype_raid == "wild_manchu" else "Highwaymen")
                tag_lbl = "STEPPE RAID!" if rtype_raid == "mongol" else ("WILD MANCHU RAID!" if rtype_raid == "wild_manchu" else "BANDIT RAID!")
                self.add_log(
                    f"{tag_lbl} {loot_label} plundered {target['name']}, stealing {stolen}g from {owner.upper()}!",
                    "rebel",
                )

        return event_battles

    def roll_imperial_event(self) -> None:
        st = self.state
        assert st is not None
        if random.random() > 0.78:
            return
        fac = st["playerFaction"]
        my_provs = self.get_faction_provinces(fac)
        if not my_provs:
            return

        rand_prov = random.choice(my_provs)
        cap_prov = st["provinces"].get(st["capitals"][fac], rand_prov)
        roll = random.random()

        if roll < 0.1:
            def apply_war_tax():
                st["gold"][fac] += 75
                rand_prov["unrest"] = min(85, rand_prov["unrest"] + 12)
                self.add_log(f"Court Decree: Levied War Tax in {rand_prov['name']} (+75g, +12% unrest).", "capital")

            def apply_ease_tariffs():
                st["gold"][fac] += 25
                rand_prov["unrest"] = max(0, rand_prov["unrest"] - 12)
                self.add_log(f"Court Decree: Eased tariffs in {rand_prov['name']} (+25g, -12% unrest).", "good")

            st["pendingEvents"].append({
                "title": "IMPERIAL TAX & MERCHANT EDICT",
                "tag": "COURT DECREE",
                "tagType": "good",
                "art": "edict",
                "emotion": "confused",
                "body": f"Your ministers debate how to fund the war chest in {rand_prov['name']}. Levying war taxes fills the treasury, while easing tariffs calms the populace.",
                "effects": "Choose your court policy:",
                "choices": [
                    {"label": "WAR TAX (+75g, +12% Unrest)", "apply": apply_war_tax},
                    {"label": "EASE TARIFFS (+25g, -12% Unrest)", "apply": apply_ease_tariffs},
                ],
            })
        elif roll < 0.19:
            bonus = 45 + random.randint(0, 24)
            st["gold"][fac] += bonus
            rand_prov["unrest"] = max(0, rand_prov["unrest"] - 10)
            self.add_log(f"BUMPER HARVEST in {rand_prov['name']}! Treasury +{bonus}g, Unrest -10%.", "good")
            st["pendingEvents"].append({
                "title": f"BUMPER HARVEST IN {rand_prov['name'].upper()}",
                "tag": "PROSPERITY",
                "tagType": "good",
                "art": "harvest",
                "emotion": "happy",
                "body": f"Favorable rains along the river valleys have yielded a rich grain harvest in {rand_prov['name']}. Peasants celebrate and taxes flow smoothly.",
                "effects": f"+{bonus}g Treasury • -10% Unrest in {rand_prov['name']}",
                "choices": [{"label": "EXCELLENT"}],
            })
        elif roll < 0.28:
            def apply_hire():
                if st["gold"][fac] >= 40:
                    st["gold"][fac] -= 40
                    rand_prov["troops"]["inf"] += 20
                    rand_prov["troops"]["cav"] += 15
                    self.add_log(f"Veteran detachment joined {rand_prov['name']} (+20 INF, +15 CAV for 40g)!", "good")
                else:
                    self.add_log(f"Could not afford the 40g stipend at {rand_prov['name']}.")

            st["pendingEvents"].append({
                "title": "BORDER COMMANDER OFFERS SERVICE",
                "tag": "MILITARY",
                "tagType": "good",
                "art": "defection",
                "emotion": "excited",
                "body": f"A veteran frontier commander arrives at {rand_prov['name']} with seasoned horsemen and musketeers, offering to join your banner for a stipend.",
                "effects": "Recruit veteran detachment (+20 INF, +15 CAV)?",
                "choices": [
                    {"label": "HIRE FOR 40g (+35 TROOPS)", "apply": apply_hire},
                    {"label": "DECLINE"},
                ],
            })
        elif roll < 0.36:
            wall_loss = min(rand_prov["wall"], 25) if rand_prov["wall"] > 0 else 0
            rand_prov["wall"] = max(0, rand_prov["wall"] - wall_loss)
            rand_prov["unrest"] = min(85, rand_prov["unrest"] + 12)
            self.add_log(f"FLOODING in {rand_prov['name']}! Walls -{wall_loss}, Unrest +12%.", "battle")
            st["pendingEvents"].append({
                "title": f"SEVERE FLOODING IN {rand_prov['name'].upper()}",
                "tag": "DISASTER",
                "tagType": "bad",
                "art": "flood",
                "emotion": "shocked",
                "body": f"Heavy seasonal rains have breached dikes near {rand_prov['name']}, damaging fortifications and displacing villagers.",
                "effects": f"{f'Wall -{wall_loss} • ' if wall_loss > 0 else ''}+12% Unrest in {rand_prov['name']}",
                "choices": [{"label": "SEND RELIEF"}],
            })
        elif roll < 0.45:
            rand_prov["unrest"] = min(85, rand_prov["unrest"] + 16)
            self.add_log(f"UNREST RISING! Secret societies agitate in {rand_prov['name']} (+16% Unrest).", "rebel")
            st["pendingEvents"].append({
                "title": f"AGITATION IN {rand_prov['name'].upper()}",
                "tag": "UNREST",
                "tagType": "bad",
                "art": "rebel",
                "portrait": "rebel_mongol" if rand_prov["id"] == "chahar" else ("rebel_manchu" if rand_prov["id"] == "mukden" else "rebel_chinese"),
                "emotion": "angry",
                "body": f"Wandering preachers and rebel scouts are stirring up discontent in {rand_prov['name']}. Pacify the province soon or risk an uprising!",
                "effects": f"+16% Unrest in {rand_prov['name']}",
                "choices": [{"label": "STAY VIGILANT"}],
            })
        elif roll < 0.54:
            def apply_foundry():
                if st["gold"][fac] >= 50:
                    st["gold"][fac] -= 50
                    if rand_prov["maxWall"] > 0:
                        rand_prov["wall"] = min(rand_prov["maxWall"], rand_prov["wall"] + 25)
                    rand_prov["troops"]["inf"] += 15
                    self.add_log(f"Cannon Foundry at {rand_prov['name']}: +25 Wall & +15 INF (-50g)!", "good")
                else:
                    self.add_log(f"Insufficient gold (50g) for Cannon Foundry at {rand_prov['name']}.")

            def apply_scrap():
                st["gold"][fac] += 20
                self.add_log(f"Sold surplus bronze at {rand_prov['name']} (+20g).")

            st["pendingEvents"].append({
                "title": "HONGYI PAO CANNON FOUNDRY",
                "tag": "ORDNANCE",
                "tagType": "good",
                "art": "edict",
                "emotion": "determined",
                "body": f"Artillery smiths at {rand_prov['name']} offer to cast heavy bronze siege cannons and reinforce the ramparts.",
                "effects": f"Fortify {rand_prov['name']} & recruit gunners?",
                "choices": [
                    {"label": "FUND FOUNDRY (50g -> +25 Wall, +15 INF)", "apply": apply_foundry},
                    {"label": "SELL SCRAP BRONZE (+20g)", "apply": apply_scrap},
                ],
            })
        elif roll < 0.63:
            def apply_relief():
                paid = min(st["gold"][fac], 45)
                st["gold"][fac] -= paid
                rand_prov["unrest"] = max(0, rand_prov["unrest"] - 15)
                self.add_log(f"Sent famine relief to {rand_prov['name']} (-{paid}g, -15% unrest).", "good")

            def apply_ignore():
                rand_prov["unrest"] = min(85, rand_prov["unrest"] + 18)
                self.add_log(f"Famine raged unchecked in {rand_prov['name']} (+18% unrest)!", "rebel")

            st["pendingEvents"].append({
                "title": f"DROUGHT & FAMINE IN {rand_prov['name'].upper()}",
                "tag": "CRISIS",
                "tagType": "bad",
                "art": "harvest",
                "emotion": "crying",
                "body": f"Locusts and drought have ruined crops around {rand_prov['name']}. Without emergency grain relief, starving peasants may turn to banditry!",
                "effects": "Open the imperial granaries?",
                "choices": [
                    {"label": "RELIEF GRAIN (-45g, -15% Unrest)", "apply": apply_relief},
                    {"label": "IGNORE (+18% Unrest)", "apply": apply_ignore},
                ],
            })
        elif roll < 0.72:
            def apply_confiscate():
                st["gold"][fac] += 55
                rand_prov["unrest"] = min(85, rand_prov["unrest"] + 6)
                self.add_log(f"Seized smuggler silver near {rand_prov['name']} (+55g).", "good")

            def apply_scouts():
                if st["gold"][fac] >= 10:
                    st["gold"][fac] -= 10
                rand_prov["troops"]["cav"] += 15
                self.add_log(f"Pressed smuggler riders into service at {rand_prov['name']} (+15 CAV)!", "good")

            st["pendingEvents"].append({
                "title": "SMUGGLER CARAVAN INTERCEPTED",
                "tag": "INTELLIGENCE",
                "tagType": "good",
                "art": "defection",
                "emotion": "wink",
                "body": f"Patrols near {rand_prov['name']} have caught illicit salt and silk smugglers sneaking past the checkpoints.",
                "effects": "Seize their silver or press them into your cavalry?",
                "choices": [
                    {"label": "CONFISCATE SILVER (+55g, +6% Unrest)", "apply": apply_confiscate},
                    {"label": "RECRUIT AS SCOUTS (+15 CAV, -10g)", "apply": apply_scouts},
                ],
            })
        elif roll < 0.81:
            st["gold"][fac] += 35
            cap_prov["troops"]["arc"] += 10
            self.add_log(f"COURT SCHOLARS: Improved logistics & bow-drills (+35g, +10 ARC in {cap_prov['name']}).", "good")
            st["pendingEvents"].append({
                "title": "IMPERIAL ACADEMY REFORM",
                "tag": "ADMINISTRATION",
                "tagType": "good",
                "art": "edict",
                "emotion": "wink",
                "body": f"Scholars and astronomers at {cap_prov['name']} have standardized tax ledgers and trained new marksmen for the capital guard.",
                "effects": f"+35g Treasury • +10 ARC in {cap_prov['name']}",
                "choices": [{"label": "SPLENDID"}],
            })
        elif roll < 0.89:
            if rand_prov["maxWall"] > 0:
                rand_prov["wall"] = min(rand_prov["maxWall"], rand_prov["wall"] + 20)
            rand_prov["troops"]["inf"] += 10
            wall_sfx = ", +20 Wall" if rand_prov["maxWall"] > 0 else ""
            self.add_log(f"GARRISON DRILL in {rand_prov['name']}: +10 INF{wall_sfx}.", "good")
            st["pendingEvents"].append({
                "title": f"GARRISON DRILL AT {rand_prov['name'].upper()}",
                "tag": "DISCIPLINE",
                "tagType": "good",
                "art": "defection",
                "emotion": "determined",
                "body": f"Strict military drills and wall repairs at {rand_prov['name']} have sharpened the local garrison's readiness.",
                "effects": f"+10 INF{' • +20 Wall' if rand_prov['maxWall'] > 0 else ''} in {rand_prov['name']}",
                "choices": [{"label": "HOLD THE LINE"}],
            })
        elif roll < 0.95:
            loss = min(total_troops(rand_prov["troops"]), 12)
            if loss > 0:
                self.apply_casualties(rand_prov["troops"], loss)
            rand_prov["unrest"] = min(85, rand_prov["unrest"] + 8)
            self.add_log(f"CAMP FEVER in {rand_prov['name']}! Lost {loss} troops, Unrest +8%.", "battle")
            st["pendingEvents"].append({
                "title": f"CAMP FEVER IN {rand_prov['name'].upper()}",
                "tag": "PLAGUE",
                "tagType": "bad",
                "art": "flood",
                "emotion": "shocked",
                "body": f"An outbreak of fever has swept through the crowded barracks of {rand_prov['name']}, thinning the garrison.",
                "effects": f"-{loss} Troops • +8% Unrest in {rand_prov['name']}",
                "choices": [{"label": "QUARANTINE"}],
            })
        else:
            cap_prov["troops"]["inf"] += 15
            cap_prov["troops"]["cav"] += 10
            self.add_log(f"VOLUNTEERS RALLY! +15 INF, +10 CAV join {cap_prov['name']}!", "good")
            st["pendingEvents"].append({
                "title": f"VOLUNTEERS RALLY TO {cap_prov['name'].upper()}!",
                "tag": "MORALE",
                "tagType": "good",
                "art": "harvest",
                "emotion": "excited",
                "body": f"Patriotic recruits and loyal retainers flock to {cap_prov['name']} to serve under your banner!",
                "effects": f"+15 INF, +10 CAV in {cap_prov['name']}",
                "choices": [{"label": "WELCOME THEM"}],
            })

    def roll_historical_milestones(self) -> None:
        st = self.state
        assert st is not None
        y = st["year"]
        fac = st["playerFaction"]
        m = st["triggeredMilestones"]

        if not m.get("hongTaiji1636") and st["turn"] >= 1:
            m["hongTaiji1636"] = True
            if st["provinces"]["mukden"]["owner"] == "qing":
                st["provinces"]["mukden"]["troops"]["cav"] += 20
                st["provinces"]["mukden"]["troops"]["inf"] += 10
            st["timeline"].append(
                f"{SEASONS[st['seasonIdx']]} {y}: Hong Taiji proclaimed the Great Qing & mobilized the Eight Banners."
            )
            self.add_log("HISTORICAL MILESTONE (1636): Hong Taiji proclaims the Great Qing at Mukden!", "capital")
            st["pendingEvents"].append({
                "title": "HONG TAIJI PROCLAIMS THE GREAT QING",
                "tag": "1636 MILESTONE",
                "tagType": "good" if fac == "qing" else "bad",
                "art": "edict",
                "emotion": "excited" if fac == "qing" else "shocked",
                "body": "Emperor Hong Taiji unites the Manchu and Mongol Eight Banners at Mukden, formally declaring the Great Qing Dynasty.",
                "effects": "Mukden receives +20 CAV, +10 INF Banner vanguard",
                "choices": [{"label": "FOR THE GREAT QING!" if fac == "qing" else "BRACE THE FRONTIER"}],
            })
        elif not m.get("wildManchu1637") and y >= 1637:
            m["wildManchu1637"] = True
            muk = st["provinces"]["mukden"]
            st["timeline"].append(
                f"{SEASONS[st['seasonIdx']]} {y}: Wild Manchu (Hurha) tribes raided the Mukden frontier."
            )
            self.add_log("HISTORICAL MILESTONE (1637): Wild Manchu tribes raid the Mukden frontier!", "rebel")
            if fac == "qing":
                def apply_pacify_manchu():
                    if st["gold"]["qing"] >= 35 and muk["owner"] == "qing":
                        st["gold"]["qing"] -= 35
                        muk["unrest"] = max(0, muk["unrest"] - 10)
                        muk["troops"]["cav"] += 15
                        self.add_log("Enlisted Hurha Wild Manchu scouts at Mukden (+15 CAV, -10% Unrest)!", "good")

                def apply_ignore_manchu():
                    if muk["owner"] == "qing":
                        muk["unrest"] = min(85, muk["unrest"] + 18)
                        self.add_log("Wild Manchu tribes stir unrest around Mukden (+18% Unrest)!", "rebel")

                st["pendingEvents"].append({
                    "title": "WILD MANCHU TRIBES (1637)",
                    "tag": "1637 MILESTONE",
                    "tagType": "rebel",
                    "art": "rebel",
                    "portrait": "rebel_manchu",
                    "emotion": "angry",
                    "body": "Amur and Hurha Wild Manchu tribes raid Qing's northern forests around Mukden. Send gifts to enlist them or brace for unrest.",
                    "effects": "Pacify Wild Manchu tribes at Mukden?",
                    "choices": [
                        {"label": "PACIFY (35g -> +15 CAV, -10% Unrest)", "apply": apply_pacify_manchu},
                        {"label": "BRACE FRONTIER (+18% Mukden Unrest)", "apply": apply_ignore_manchu},
                    ],
                })
            else:
                if muk["owner"] == "qing":
                    muk["unrest"] = min(85, muk["unrest"] + 18)
                st["pendingEvents"].append({
                    "title": "WILD MANCHU RAIDS ON MUKDEN",
                    "tag": "1637 MILESTONE",
                    "tagType": "good",
                    "art": "rebel",
                    "portrait": "rebel_manchu",
                    "emotion": "wink",
                    "body": "Hurha and Amur Wild Manchu tribes strike Qing's northern rear at Mukden, forcing Hong Taiji to divert Banners north.",
                    "effects": "Mukden Unrest +18%",
                    "choices": [{"label": "EXPLOIT THE DISTRACTION"}],
                })
        elif not m.get("northern1639") and y >= 1639:
            m["northern1639"] = True
            st["timeline"].append(
                f"{SEASONS[st['seasonIdx']]} {y}: Hong Taiji's Northern Campaigns pressed the Liaodong frontier."
            )
            self.add_log("HISTORICAL MILESTONE (1639): Hong Taiji's Northern Campaigns intensify!", "capital")
            if fac == "ming":
                def apply_reinforce():
                    if st["gold"]["ming"] >= 45 and st["provinces"]["ningyuan"]["owner"] == "ming":
                        st["gold"]["ming"] -= 45
                        st["provinces"]["ningyuan"]["troops"]["inf"] += 25
                        st["provinces"]["ningyuan"]["troops"]["arc"] += 15
                        self.add_log("Hong Chengchou reinforced Ningyuan (+25 INF, +15 ARC)!", "good")

                st["pendingEvents"].append({
                    "title": "HONG TAIJI'S NORTHERN CAMPAIGNS",
                    "tag": "1639 MILESTONE",
                    "tagType": "bad",
                    "art": "defection",
                    "emotion": "determined",
                    "body": "Qing armies under Hong Taiji and Dorgon sweep across the northern passes. General Hong Chengchou requests funds to reinforce Ningyuan.",
                    "effects": "Send emergency reinforcements to Ningyuan?",
                    "choices": [
                        {"label": "REINFORCE (45g -> +25 INF, +15 ARC)", "apply": apply_reinforce},
                        {"label": "HOLD TREASURY"},
                    ],
                })
            else:
                if st["provinces"]["jinzhou"]["owner"] == "qing":
                    st["provinces"]["jinzhou"]["troops"]["cav"] += 20
                    st["provinces"]["jinzhou"]["troops"]["inf"] += 15
                st["pendingEvents"].append({
                    "title": "HONG TAIJI'S NORTHERN CAMPAIGNS",
                    "tag": "1639 MILESTONE",
                    "tagType": "good",
                    "art": "defection",
                    "emotion": "determined",
                    "body": "Under Hong Taiji and Prince Dorgon, fresh Banner detachments mass along the Liaodong corridor to break the Ming defenses.",
                    "effects": "Jinzhou receives +20 CAV, +15 INF",
                    "choices": [{"label": "ADVANCE!"}],
                })
        elif not m.get("shun1641") and y >= 1641:
            m["shun1641"] = True
            xian = st["provinces"]["xian"]
            kaifeng = st["provinces"]["kaifeng"]
            if xian["owner"] == "ming":
                xian["unrest"] = min(85, xian["unrest"] + 25)
            if kaifeng["owner"] == "ming":
                kaifeng["unrest"] = min(85, kaifeng["unrest"] + 15)
            st["timeline"].append(f"{SEASONS[st['seasonIdx']]} {y}: Li Zicheng's peasant uprising surged across Shaanxi and Henan.")
            self.add_log("HISTORICAL MILESTONE (1641): Li Zicheng's peasant uprising ignites across Shaanxi and Henan!", "rebel")
            st["pendingEvents"].append({
                "title": "LI ZICHENG'S PEASANT UPRISING",
                "tag": "1641 MILESTONE",
                "tagType": "rebel",
                "art": "rebel",
                "portrait": "rebel_chinese",
                "body": "Peasant leader Li Zicheng—the 'Dashing King'—rallies starving multitudes across Shaanxi and Henan, threatening the Ming heartland.",
                "effects": "Xi'an Unrest +25% • Kaifeng Unrest +15%",
                "choices": [{"label": "WATCH THE WEST"}],
            })
        elif not m.get("daxi1643") and y >= 1643:
            m["daxi1643"] = True
            for pid in ("wuchang", "chengdu"):
                prov = st["provinces"][pid]
                if prov["owner"] == "ming":
                    prov["unrest"] = min(85, prov["unrest"] + 22)
            st["timeline"].append(f"{SEASONS[st['seasonIdx']]} {y}: Zhang Xianzhong's Daxi rebellion swept the Yangtze & Sichuan.")
            self.add_log("HISTORICAL MILESTONE (1643): Zhang Xianzhong's Daxi uprising erupts in Wuchang & Chengdu!", "rebel")
            st["pendingEvents"].append({
                "title": "ZHANG XIANZHONG'S DAXI UPRISING",
                "tag": "1643 MILESTONE",
                "tagType": "rebel",
                "art": "rebel",
                "portrait": "rebel_chinese",
                "body": "Rebel warlord Zhang Xianzhong strikes along the middle Yangtze and Sichuan basin, threatening Wuchang and Chengdu.",
                "effects": "Wuchang & Chengdu Unrest +22%",
                "choices": [{"label": "THE SOUTH TREMBLES"}],
            })
        elif not m.get("shun1644") and ((y == 1643 and st["seasonIdx"] == 1 and m.get("daxi1643")) or y >= 1644):
            m["shun1644"] = True
            xian = st["provinces"]["xian"]
            bj = st["provinces"]["beijing"]
            if xian["owner"] == "ming":
                xian["owner"] = "rebel"
                xian["rebelType"] = "rebel"
                xian["unrest"] = 50
                xian["troops"] = {"inf": 50, "arc": 35, "cav": 20}
            elif xian["owner"] == "rebel":
                xian["troops"]["inf"] += 30
                xian["troops"]["arc"] += 20
            if bj["owner"] == "ming":
                bj["unrest"] = min(85, bj["unrest"] + 25)
                bj["wall"] = max(0, bj["wall"] - 30)
                if fac != "ming" and total_troops(bj["troops"]) < 35:
                    bj["owner"] = "rebel"
                    bj["rebelType"] = "rebel"
                    bj["troops"] = {"inf": 40, "arc": 25, "cav": 15}
                    self.check_capital_consequences("beijing", "ming", "rebel")
            st["timeline"].append(f"{SEASONS[st['seasonIdx']]} {y}: Li Zicheng proclaimed the Great Shun Dynasty in Xi'an.")
            self.add_log("HISTORICAL MILESTONE (1644): Li Zicheng proclaims the Great Shun Dynasty & marches on Beijing!", "rebel")
            st["pendingEvents"].append({
                "title": "GREAT SHUN PROCLAIMED (1644)",
                "tag": "1644 SHUN UPRISING",
                "tagType": "rebel",
                "art": "rebel",
                "portrait": "rebel_chinese",
                "emotion": "shocked" if fac == "ming" else "determined",
                "body": "Li Zicheng proclaims the Great Shun Dynasty in Xi'an and marches north toward Beijing! Ming's northern defenses face collapse.",
                "effects": "Xi'an rises for Shun • Beijing -30 Wall & +25% Unrest",
                "choices": [{"label": "DEFEND THE CAPITAL!" if fac == "ming" else "SEIZE THE MOMENT"}],
            })
        elif not m.get("wuSangui1644") and y >= 1644 and m.get("shun1644"):
            m["wuSangui1644"] = True
            st["timeline"].append(f"{SEASONS[st['seasonIdx']]} {y}: Wu Sangui's fateful stand at Shanhai Pass.")
            self.add_log("HISTORICAL MILESTONE (1644): General Wu Sangui holds the fate of Shanhai Pass!", "capital")
            if fac == "qing":
                wu_dest = (
                    st["provinces"]["shanhai"]
                    if st["provinces"]["shanhai"]["owner"] == "qing"
                    else (
                        st["provinces"]["jinzhou"]
                        if st["provinces"]["jinzhou"]["owner"] == "qing"
                        else st["provinces"][st["capitals"]["qing"]]
                    )
                )

                def apply_wu_qing():
                    if st["gold"]["qing"] >= 40:
                        st["gold"]["qing"] -= 40
                        wu_dest["troops"]["inf"] += 30
                        wu_dest["troops"]["arc"] += 20
                        self.add_log(f"Wu Sangui joined Qing! +30 INF, +20 ARC at {wu_dest['name']}!", "capital")

                st["pendingEvents"].append({
                    "title": "WU SANGUI AT SHANHAI PASS (1644)",
                    "tag": "1644 TURNING POINT",
                    "tagType": "good",
                    "art": "edict",
                    "emotion": "excited",
                    "body": "With rebels threatening Beijing, Ming General Wu Sangui offers to open Shanhai Pass and join the Qing banners against the chaos!",
                    "effects": "Enlist Wu Sangui's Guan-Ning army?",
                    "choices": [
                        {"label": f"ALLIANCE (40g -> +30 INF, +20 ARC at {wu_dest['name']})", "apply": apply_wu_qing},
                        {"label": "RELY ON BANNERS ALONE"},
                    ],
                })
            else:
                def apply_wu_ming():
                    dest = (
                        st["provinces"]["shanhai"]
                        if st["provinces"]["shanhai"]["owner"] == "ming"
                        else st["provinces"][st["capitals"]["ming"]]
                    )
                    if st["gold"]["ming"] >= 50 and dest:
                        st["gold"]["ming"] -= 50
                        dest["troops"]["inf"] += 25
                        dest["troops"]["cav"] += 20
                        self.add_log(f"Secured Wu Sangui's loyalty at {dest['name']} (+25 INF, +20 CAV)!", "good")

                def apply_wu_refuse():
                    st["provinces"]["shanhai"]["unrest"] = min(85, st["provinces"]["shanhai"]["unrest"] + 20)
                    self.add_log("Wu Sangui's unpaid troops grow mutinous at Shanhai Pass!", "rebel")

                st["pendingEvents"].append({
                    "title": "WU SANGUI AT SHANHAI PASS (1644)",
                    "tag": "1644 TURNING POINT",
                    "tagType": "bad",
                    "art": "edict",
                    "emotion": "confused",
                    "body": "General Wu Sangui's Guan-Ning veterans at Shanhai Pass are unpaid and surrounded by threats. Secure his loyalty before he defects!",
                    "effects": "Pay emergency stipend to Wu Sangui?",
                    "choices": [
                        {"label": "PAY 50g (+25 INF, +20 CAV at Shanhai/Beijing)", "apply": apply_wu_ming},
                        {"label": "REFUSE (+20% Unrest at Shanhai Pass)", "apply": apply_wu_refuse},
                    ],
                })

    def get_campaign_summary(self) -> Dict[str, Any]:
        st = self.state
        assert st is not None
        fac = st["playerFaction"]
        cities = len(self.get_faction_provinces(fac))
        troops = self.get_faction_troop_count(fac)
        gold = st["gold"][fac]
        won = bool(st["gameOver"] and st["gameOver"]["winner"] == fac)
        score = cities * 120 + troops + math.floor(gold * 0.5) + (500 if won else 0)
        if won and st["year"] >= 1644:
            score += 200

        if score >= 2200:
            rank = "S • MANDATE OF HEAVEN"
        elif score >= 1500:
            rank = "A • GRAND UNIFIER"
        elif score >= 950:
            rank = "B • IRON COMMANDER"
        else:
            rank = "C • CONTESTED REGENT"

        tl = list(st["timeline"])
        if st["gameOver"]:
            tl.append(f"{SEASONS[st['seasonIdx']]} {st['year']}: {st['gameOver']['reason']}")
        return {"score": score, "rank": rank, "cities": cities, "troops": troops, "gold": gold, "timeline": tl}

    def pop_pending_event(self) -> Optional[Dict[str, Any]]:
        if not self.state or not self.state["pendingEvents"]:
            return None
        return self.state["pendingEvents"].pop(0)

    def _slot_path(self, slot_id: str) -> str:
        return os.path.join(get_save_dir(), f"{slot_id}.json")

    def save_to_slot(self, slot_id: str) -> Dict[str, Any]:
        st = self.state
        if not st:
            return {"ok": False, "msg": "No active campaign to save."}
        fac = st["playerFaction"]
        cities = len(self.get_faction_provinces(fac))
        troops = self.get_faction_troop_count(fac)
        season = SEASONS[st["seasonIdx"]]
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        prov_save = {}
        for pid, p in st["provinces"].items():
            prov_save[pid] = {
                "owner": p["owner"],
                "wall": p["wall"],
                "unrest": p["unrest"],
                "rebelType": p.get("rebelType"),
                "chaharCooldown": p.get("chaharCooldown", 0),
                "chaharStubborn": p.get("chaharStubborn", False),
                "troops": clone_troops(p["troops"]),
            }

        payload = {
            "version": 1,
            "meta": {
                "slot": slot_id,
                "savedAt": now_str,
                "faction": fac,
                "turn": st["turn"],
                "year": st["year"],
                "season": season,
                "cities": cities,
                "troops": troops,
                "gold": st["gold"][fac],
            },
            "state": {
                "turn": st["turn"],
                "year": st["year"],
                "seasonIdx": st["seasonIdx"],
                "playerFaction": st["playerFaction"],
                "aiFaction": st["aiFaction"],
                "ordersLeft": st["ordersLeft"],
                "gold": dict(st["gold"]),
                "capitals": dict(st["capitals"]),
                "mingRelocated": st["mingRelocated"],
                "qingRelocated": st.get("qingRelocated", False),
                "bannersRallied": st["bannersRallied"],
                "selectedId": st["selectedId"],
                "provinces": prov_save,
                "logs": list(st["logs"]),
                "triggeredMilestones": dict(st["triggeredMilestones"]),
                "timeline": list(st["timeline"]),
                "gameOver": copy.deepcopy(st["gameOver"]),
            },
        }
        try:
            with open(self._slot_path(slot_id), "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "msg": f"Save failed: {exc}"}

    def load_from_slot(self, slot_id: str) -> Dict[str, Any]:
        path = self._slot_path(slot_id)
        if not os.path.exists(path):
            return {"ok": False, "msg": "Save slot is empty."}
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            sdata = payload["state"]
        except Exception as exc:
            return {"ok": False, "msg": f"Failed to read save: {exc}"}

        provinces: Dict[str, Dict[str, Any]] = {}
        saved_provs = sdata.get("provinces", {})
        for base_p in PROVINCES:
            pc = copy.deepcopy(base_p)
            sp = saved_provs.get(pc["id"])
            if sp:
                pc["owner"] = sp["owner"]
                pc["wall"] = sp["wall"]
                pc["unrest"] = sp["unrest"]
                pc["rebelType"] = sp.get("rebelType")
                pc["chaharCooldown"] = sp.get("chaharCooldown", 0)
                pc["chaharStubborn"] = sp.get("chaharStubborn", False)
                pc["troops"] = clone_troops(sp["troops"])
            else:
                pc["wall"] = pc["maxWall"]
                pc["rebelType"] = None
                pc["chaharCooldown"] = 0
                pc["chaharStubborn"] = False
                pc["troops"] = clone_troops(pc["troops"])
            provinces[pc["id"]] = pc

        self.state = {
            "turn": sdata["turn"],
            "year": sdata["year"],
            "seasonIdx": sdata["seasonIdx"],
            "playerFaction": sdata["playerFaction"],
            "aiFaction": sdata["aiFaction"],
            "ordersLeft": sdata["ordersLeft"],
            "gold": dict(sdata["gold"]),
            "capitals": dict(sdata["capitals"]),
            "mingRelocated": bool(sdata.get("mingRelocated", False)),
            "qingRelocated": bool(sdata.get("qingRelocated", False)),
            "bannersRallied": bool(sdata.get("bannersRallied", False)),
            "selectedId": sdata.get("selectedId", "mukden"),
            "marchMode": False,
            "raidModeType": None,
            "provinces": provinces,
            "logs": list(sdata.get("logs", [])),
            "pendingEvents": [],
            "recentMarches": [],
            "aiActions": [],
            "triggeredMilestones": dict(sdata.get("triggeredMilestones", {})),
            "timeline": list(sdata.get("timeline", [])),
            "gameOver": sdata.get("gameOver"),
            "lastFlash": None,
        }
        return {"ok": True}

    def list_save_slots(self) -> List[Dict[str, Any]]:
        slots = [
            ("autosave", "AUTO-SAVE"),
            ("slot_1", "SLOT 1"),
            ("slot_2", "SLOT 2"),
            ("slot_3", "SLOT 3"),
        ]
        result: List[Dict[str, Any]] = []
        for slot_id, label in slots:
            path = self._slot_path(slot_id)
            meta = None
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        meta = json.load(f).get("meta")
                except Exception:
                    meta = None
            result.append({"id": slot_id, "label": label, "meta": meta})
        return result

