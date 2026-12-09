# G.U.L.P Habit Tracker

**A stylish, fully customisable habit tracker for Windows.**

Made by **Dhruv J Prakash** (Owner and Author).

---
NOTE  : Windows may show "Windows protected your PC" because the app isn't code-signed yet. Click **More info**, then **Run anyway**. The full source code is in this repository.

## Features

- **Today view:** tick off your habits for the day, see your progress ring, and get a daily line of motivation.
- **Week view:** a clickable weekly grid so you can log or fix any day quickly.
- **Insights:** streaks, a heatmap, and a 12-week trend so you can see how consistent you really are.
- **Presets:** ready-made habits and one-click habit packs, recommended from your profile.
- **Profile:** your name, age, occupation, goal and an optional photo.
- **Themes:** 7 built-in themes (Obsidian Gold, Midnight Neon, Ivory Light, Forest Emerald, Royal Amethyst, Crimson Noir, Slate Blue), plus your own custom colours.
- **Fonts and UI size:** choose from a curated list of fonts and adjust the text size.
- **Backgrounds:** use a solid colour or your own picture, with adjustable opacity, blur and fit.
- **Fine-tuning:** panel transparency, corner roundness, emoji on or off, and choose which day your week starts on.
- **Backup and import:** back up your data any time, and import habits from older versions.
- **Local storage:** your data is stored on your own computer in a SQLite database.

---

## Download (Windows)

1. Go to the **[Releases](../../releases)** page of this repository.
2. Download the latest `.zip` file.
3. Extract the **whole folder** (the app will not run without the `_internal` folder inside it).
4. Open the folder and double-click **GULP Habit Tracker.exe**.

---

## Run from source

You need Python 3 installed.

```
pip install -r requirements.txt
python gulp_habit_tracker.py
```

## Build the app yourself

```
pip install pyinstaller
pyinstaller --noconfirm --windowed --name "GULP Habit Tracker" --icon gulp_icon.ico gulp_habit_tracker.py
```

The finished app appears in `dist/GULP Habit Tracker/`.

---

## Copyright and License

Copyright © 2026 **Dhruv J Prakash**. All rights reserved except as granted by the license below.

This project is released under the **MIT License**. See the [LICENSE](LICENSE) file for the full text. In short, you may use, modify and share this software, but you must keep the copyright notice and credit the original author in all copies or substantial portions of it.

The G.U.L.P name, logo and icon are the work of Dhruv J Prakash.

---

## Disclaimer and Responsible Use

- The author does **not** encourage the misuse of this software. That includes claiming it as your own work, removing the author's credit, or redistributing it in a way that breaks the license.
- Anyone who copies, modifies or redistributes this project is **solely responsible** for doing so within the license terms and the law. The author is **not liable** for any consequences, legal or otherwise, that result from someone's misuse or unlicensed copying of this software.
- This software is provided **"as is"**, without warranty of any kind. The author is not liable for any damage, data loss or other problems arising from its use. Back up your data regularly.

---

## Contact

Found a bug or have an idea? Open an **Issue** on this repository.

Made with care by **Dhruv J Prakash**.
