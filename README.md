<div align="center">

# 🐉 DRAGON & BANNER: THE MING – QING TRANSITION (1636)

### *"Year 1636 AD — You, my Lord, will defend China. Ming or Qing: which banner shall you defend?"*

<table>
  <tr>
    <td align="center" width="220">
      <img src="assets/portraits/ming_determined.png" width="128" alt="Ming Court Advisor" /><br/>
      <img src="assets/flag_ming.png" width="32" alt="Ming Flag" /><br/>
      <strong>GREAT MING</strong><br/>
      <sub>Capital: Beijing (Fallback: Nanjing)</sub>
    </td>
    <td align="center" width="260">
      <strong>1636 AD • IMPERIAL CHRONICLE</strong><br/><br/>
      The Mandate of Heaven trembles.<br/>
      Beyond the Great Wall, the Eight Banners gather at <strong>Mukden</strong>.<br/>
      Within the Middle Kingdom, the <strong>Ming</strong> court defends <strong>Beijing</strong>,<br/>
      while rebellions ignite across the realm.
    </td>
    <td align="center" width="220">
      <img src="assets/portraits/qing_determined.png" width="128" alt="Qing Banner Advisor" /><br/>
      <img src="assets/flag_qing.png" width="32" alt="Qing Flag" /><br/>
      <strong>GREAT QING</strong><br/>
      <sub>Capital: Mukden</sub>
    </td>
  </tr>
</table>

</div>

---

## ⚔️ How to Play

### Download & Run
- **Standalone Executables (Recommended):** Download `DragonAndBanner-Linux` or `DragonAndBanner-Windows.exe` from the **Releases** page and run directly.
- **From Python Source:**
  ```bash
  pip install pygame-ce numpy
  python main.py
  ```

### Campaign Rules
1. **Victory & Capitals:** Capture the enemy's final capital (or all of their provinces) to win. If **Beijing** falls, the Ming court flees south and proclaims **Nanjing** as its new Imperial Capital!
2. **3 Orders Per Turn:** Click any province you own to **Recruit** (`+25 INF / ARC / CAV`), **March / Attack**, **Caravan Raid / Loot Village**, or **Repair Walls & Pacify**.
3. **Troop Triangle:**
   - **Infantry (`INF`)** beats Cavalry and excels in city sieges.
   - **Archers (`ARC`)** beat Infantry and are deadly defending city walls.
   - **Cavalry (`CAV`)** beats Archers and dominates open Plains & Steppes, but struggles in sieges.
4. **Siege Layer:** Fortified cities resist with their Wall Garrison even if `0` field troops defend them.
5. **Rebels & Chahar:** Unrest sparks peasant/bandit uprisings that cut neighboring tax income by 20% and slow battles. In **Chahar**, Ming cannot hold the open steppe—pushing in triggers a massive Mongol 2nd wave before Ming withdraws behind the Great Wall.

### Controls
| Input | Action |
| :--- | :--- |
| **Mouse Click** | Select provinces, issue orders, move squads in manual battle |
| **`1` / `2` / `3`** | Select Infantry / Archers / Cavalry squad in battle |
| **`WASD` / `Arrow Keys`** | Move selected squad (when `AUTO-PLAY` is OFF) |
| **`Space`** | Manual Volley / Charge boost in battle |
| **`F11` / `Alt+Enter`** | Toggle **Windowed / Fullscreen** mode |
| **`Esc`** | Open **Imperial Menu** (Save, Load, Title Screen, Quit) |

### Saves
- **3 Manual Save Slots** + **Auto-Save** at the start of every season:
  - **Linux:** `~/.local/share/DragonAndBanner/saves/`
  - **Windows:** `%APPDATA%\DragonAndBanner\saves\`

---

## 📜 Inspirations

- **KOEI 16-Bit Grand Strategy** (*Romance of the Three Kingdoms* series) — Beveled blue-and-gold command panels, seasonal economy, province unrest, and court advisors.
- **Infogrames' *North & South* (1989)** — Real-time tactical field battles, manual squad control, supply caravan raids, and village looting mini-games.
- **Ming–Qing Transition History (1636–1644)** — Hong Taiji's proclamation of the Great Qing, Shanhai Pass, Li Zicheng's Shun uprising, Wu Sangui's stand, and the Southern Ming fallback to Nanjing.

---

```text
╔══════════════════════════════════════════════════════════════════════════════╗
║  _  __          _                              _    _  __                    ║
║ | |/ /___  _ __(_) _ __ ___   ___ __ _ _ __   / \  | |/ /                    ║
║ | ' // _ \| '__| || '_ ` _ \ / __/ _` | '_ \ / _ \ | ' /                     ║
║ | . \  __/| |  | || | | | | | (_| (_| | | | / ___ \| . \                     ║
║ |_|\_\___||_|  |_||_| |_| |_|\___\__,_|_| |_/_/   \_\_|\_\                   ║
║                                                                              ║
║   PRESENTS: DRAGON & BANNER - THE MING-QING TRANSITION (1636)                ║
║ ---------------------------------------------------------------------------- ║
║   PLATFORM ...... : Linux (x86_64) / Windows (x64) / Python 3.12 (Pygame-CE) ║
║   GENRE ......... : Retro 16-Bit Imperial Strategy & Real-Time Tactics       ║
║   DISPLAY ....... : Windowed (1280x760 Resizable) & Fullscreen [F11]         ║
║   AUDIO ......... : Synthesized 16-Bit Chiptune BGM & Pentatonic SFX         ║
║ ---------------------------------------------------------------------------- ║
║   "The Mandate of Heaven awaits. Choose your banner and seize the realm!"    ║
╚══════════════════════════════════════════════════════════════════════════════╝
```
