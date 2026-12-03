"""v108.190: the note's screenshots, the game's settings file and Borderless, the viewer's zoom (no Qt)."""

import json
import os

import pytest

from spnav_mapper import game_settings as gs
from spnav_mapper import image_zoom as zoom
from spnav_mapper import note_images as ni
from spnav_mapper import profile_note

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPG = b"\xff\xd8\xff\xe0" + b"\x01" * 40


# --- The note's images ----------------------------------------------------------
def test_a_picture_is_kept_as_base64_with_its_caption_and_time():
    image = ni.new_image(PNG, "  Movement   tab ", 2560, 1440, taken="2026-11-23 18:30")
    assert image["format"] == "png" and image["caption"] == "Movement tab"
    assert (image["width"], image["height"], image["taken"]) == (2560, 1440, "2026-11-23 18:30")
    assert ni.image_bytes(image) == PNG
    assert ni.new_image(JPG)["format"] == "jpg"
    assert ni.new_image(b"GIF89a....") is None  # PNG and JPEG only
    assert ni.image_label(image) == "2026-11-23 18:30 — Movement tab"


def test_pictures_read_from_a_file_are_checked():
    good = ni.new_image(PNG, "a")
    kept = ni.clean_images([good, good, {"data": "not base64!"}, {"data": "AAAAAAAAAAAAAAAAAAAA"}, "x", None])
    assert kept == [good]  # each once; what is not a PNG or JPEG is dropped
    many = [ni.new_image(PNG + bytes([n]), str(n)) for n in range(ni.MAX_IMAGES + 5)]
    assert len(ni.clean_images(many)) == ni.MAX_IMAGES


def test_merging_skips_what_is_there_and_can_replace_by_caption():
    old = [ni.new_image(PNG + b"1", "Movement tab"), ni.new_image(PNG + b"2", "Combat tab")]
    merged, report = ni.merge_images(old, [old[0], ni.new_image(PNG + b"3", "Audio")])
    assert [i["caption"] for i in merged] == ["Movement tab", "Combat tab", "Audio"]
    assert report == {"added": 1, "replaced": 0, "skipped": 1, "full": 0}
    newer = ni.new_image(PNG + b"4", "movement TAB")
    merged, report = ni.merge_images(old, [newer], replace_same_caption=True)
    assert merged[0]["data"] == newer["data"] and len(merged) == 2 and report["replaced"] == 1
    merged, report = ni.merge_images(old, [newer])  # without: added beside it
    assert len(merged) == 3 and report["added"] == 1
    assert ni.report_text({"added": 2, "replaced": 1, "skipped": 1, "full": 0}) == (
        "2 added, 1 replaced, 1 already there"
    )


def test_the_clipboard_copy_keeps_captions():
    images = [ni.new_image(PNG, "Movement tab")]
    assert ni.images_from_clip(ni.clip_payload(images)) == images
    assert ni.images_from_clip(b"not json") == [] and ni.images_from_clip(b'{"x": 1}') == []


def test_sizes():
    # v108.203: "Save the image at half size" removed: no half_size any more.
    assert not hasattr(ni, "half_size") and not hasattr(ni, "HALF_PREFERENCE")
    assert ni.size_text(0) == "0 KB" and ni.size_text(5 * 1024 * 1024) == "5.0 MB"
    assert ni.images_summary([ni.new_image(PNG)]) == "1 screenshot · 1 KB" and ni.images_summary([]) == ""


def test_profiles_to_copy_into_list_the_same_game_first(tmp_path):
    for name, exe in (
        ("bo6", r"C:\Games\cod.exe"),
        ("alpha", ""),
        ("mw4", r"D:\CoD\cod.exe"),
        ("me", "cod.exe"),
    ):
        (tmp_path / f"{name}.json").write_text(json.dumps({"axes": {}, "target_exe": exe}))
    (tmp_path / "last_config.json").write_text(json.dumps({"axes": {}}))
    (tmp_path / "settings.json").write_text(json.dumps({"no": "axes"}))
    found = ni.profiles_for_copy(str(tmp_path), str(tmp_path / "me.json"), r"E:\cod.exe")
    assert [(name, same) for _path, name, same in found] == [("bo6", True), ("mw4", True), ("alpha", False)]


# --- In the profile file ------------------------------------------------------------
def test_a_note_with_pictures_is_written_into_the_profile(tmp_path):
    path = tmp_path / "game.json"
    path.write_text(json.dumps({"axes": {}, "comment1": "kept"}))
    image = ni.new_image(PNG, "Movement tab")
    profile_note.write_note_to_profile(str(path), "Bind Prone", True, str(tmp_path / "b"), images=[image])
    saved = json.loads(path.read_text())
    assert saved["note"] == {"text": "Bind Prone", "important": True, "images": [image]}
    assert saved["comment1"] == "kept"
    # Only the text changed: the file's images stay (KEEP), and other fields can come with it.
    profile_note.write_note_to_profile(
        str(path), "Bind Prone to Ctrl", False, str(tmp_path / "b"), extra={"capture": {"screen": "D2"}}
    )
    saved = json.loads(path.read_text())
    assert saved["note"]["images"] == [image] and saved["capture"] == {"screen": "D2"}
    # Images without text are a note too; no text and no images: no note.
    assert profile_note.note_to_config("", True, [image]) == {
        "text": "",
        "important": False,
        "images": [image],
    }
    assert profile_note.note_to_config("Only text", True) == {"text": "Only text", "important": True}
    assert profile_note.note_to_config("", False, []) is None


def test_last_config_does_not_repeat_the_pictures():
    image = ni.new_image(PNG)
    cfg = {"axes": {}, "note": {"text": "t", "important": False, "images": [image]}}
    assert profile_note.without_note_images(cfg)["note"] == {"text": "t", "important": False}
    assert cfg["note"]["images"] == [image]  # the profile's own data is unchanged
    assert "note" not in profile_note.without_note_images({"note": {"text": "", "images": [image]}})
    plain = {"note": {"text": "t", "important": True}}
    assert profile_note.without_note_images(plain) is plain


def test_copying_pictures_into_another_profile_keeps_its_note_text(tmp_path):
    path = tmp_path / "bo6.json"
    path.write_text(json.dumps({"axes": {}, "note": {"text": "BO6's own", "important": True}}))
    images = [ni.new_image(PNG + b"1", "Movement tab"), ni.new_image(PNG + b"2", "Combat tab")]
    report = profile_note.copy_images_to_profile(str(path), images, str(tmp_path / "b"))
    assert report["added"] == 2
    saved = json.loads(path.read_text())["note"]
    assert (saved["text"], saved["important"], len(saved["images"])) == ("BO6's own", True, 2)
    before = path.stat().st_mtime_ns
    assert profile_note.copy_images_to_profile(str(path), images, str(tmp_path / "b"))["skipped"] == 2
    assert path.stat().st_mtime_ns == before  # nothing changed: not written


def test_the_name_tip_counts_the_pictures():
    image = ni.new_image(PNG)
    assert profile_note.name_tip("", False, True, [image]).startswith("Note: 1 screenshot")
    assert profile_note.name_tip("Text", False, True, [image]).endswith("With 1 screenshot · 1 KB.")


# --- The game's settings file ---------------------------------------------------------
MW4 = (
    "// Fullscreen mode\r\n"
    "DisplayMode@0;22564;43096 = Fullscreen // one of Windowed, Fullscreen, Fullscreen borderless window, "
    "Fullscreen borderless extended window\r\n\r\n"
    "// Monitor name of the monitor used to display the game\r\nMonitor@0;2059;35888 = ASUS VG32VQR\r\n\r\n"
    "/// Fullscreen mode preference\r\n"
    "PreferredDisplayMode@0;15994;11445 = Fullscreen borderless window // one of Fullscreen, "
    "Fullscreen borderless window, Fullscreen borderless extended window\r\n"
)
MWIII = (
    "// Fullscreen mode\n"
    'DisplayMode:0.0 = "Fullscreen" // one of [Windowed, Fullscreen, Fullscreen borderless window, '
    "Fullscreen borderless extended window]\n"
    '// Fullscreen mode preference\nPreferredDisplayMode:0.0 = "Fullscreen borderless window" // one of [...]\n'
)
COLD_WAR = '// 0 - Windowed, 1 - Fullscreen, 2 - Fullscreen Window, 3 - Fullscreen Extended Window\nfullscreen_mode = "1" // 0 to 3\n'
VANGUARD = '  // Fullscreen mode \nDisplayMode = "Fullscreen"\n'
MW2019 = 'seta x "1"\nsetcl -1492172900 "Fullscreen"\n'
BF4 = "GstRender.FullscreenEnabled 1\nGstRender.FullscreenMode 0\nGstRender.FullscreenRefreshRate 164.554\n"


@pytest.mark.parametrize(
    "text, fmt, mode, value, monitor",
    [
        (MW4, "cod", gs.EXCLUSIVE, "Fullscreen", "ASUS VG32VQR"),
        (
            MW4.replace("= Fullscreen //", "= Fullscreen borderless window //"),
            "cod",
            gs.BORDERLESS,
            "Fullscreen borderless window",
            "ASUS VG32VQR",
        ),
        (MWIII, "cod_cst", gs.EXCLUSIVE, "Fullscreen", ""),
        (COLD_WAR, "cold_war", gs.EXCLUSIVE, "1", ""),
        (COLD_WAR.replace('"1"', '"2"'), "cold_war", gs.BORDERLESS, "2", ""),
        (VANGUARD, "vanguard", gs.EXCLUSIVE, "Fullscreen", ""),
        (MW2019, "mw2019", gs.EXCLUSIVE, "Fullscreen", ""),
        (BF4, "battlefield", gs.FULLSCREEN, "1", ""),
        ("GstRender.FullscreenEnabled 0\n", "battlefield", gs.WINDOWED, "0", ""),
        ("nothing here", "", gs.UNKNOWN, "", ""),
    ],
)
def test_the_display_mode_is_read_from_each_format(text, fmt, mode, value, monitor):
    info = gs.read_text(text)
    assert (info["format"], info["mode"], info["value"], info["monitor"]) == (fmt, mode, value, monitor)


def test_bo6s_two_copies_are_read_the_last_saved_first(tmp_path):
    first, second = tmp_path / "s.1.0.cod24.txt0", tmp_path / "s.1.0.cod24.txt1"
    first.write_bytes(MW4.encode())
    second.write_bytes(MW4.replace("Fullscreen //", "Windowed //", 1).encode())
    os.utime(first, (1_000_000, 1_000_000))
    os.utime(second, (2_000_000, 2_000_000))  # saved last: read
    info = gs.read_settings(str(first))
    assert info["files"] == [str(second), str(first)] and info["mode"] == gs.WINDOWED
    # v108.197: the Mapper only reads them (the switch to Borderless is gone).
    assert not hasattr(gs, "switch_to_borderless") and first.read_bytes() == MW4.encode()


def test_paths_under_any_user_name():
    folders = gs.user_folders(
        "/home/don/OneDrive/Documents",
        {
            "USERPROFILE": "/home/don",
            "LOCALAPPDATA": "/home/don/AppData/Local",
            "APPDATA": "/home/don/AppData/Roaming",
        },
    )
    mw4 = "/home/don/AppData/Local/Activision/Call of Duty/players/s.1.0.cod26.txt"
    portable = gs.to_portable(mw4, folders)
    assert portable == os.path.join(
        "%LOCALAPPDATA%", "Activision", "Call of Duty", "players", "s.1.0.cod26.txt"
    )
    bo6 = "/home/don/OneDrive/Documents/Call of Duty/players/s.1.0.cod24.txt0"
    assert gs.to_portable(bo6, folders).startswith("%DOCUMENTS%")  # the longest folder wins
    elsewhere = gs.user_folders("", {"USERPROFILE": "/home/ann", "LOCALAPPDATA": "/home/ann/AppData/Local"})
    assert gs.from_portable(portable, elsewhere) == (
        "/home/ann/AppData/Local/Activision/Call of Duty/players/s.1.0.cod26.txt"
    )
    assert (
        gs.from_portable("%DOCUMENTS%\\Call of Duty\\x.txt0", elsewhere)
        == "/home/ann/Documents/Call of Duty/x.txt0"
    )
    assert gs.to_portable("/srv/games/x.txt", folders) == "/srv/games/x.txt"


def test_the_monitor_is_chosen_in_order():
    names = [r"\\.\DISPLAY1", r"\\.\DISPLAY2"]
    d1, d2 = names
    assert gs.choose_screen(names, remembered=d1, game=d2) == (d1, "chosen for this profile")
    assert gs.choose_screen(names, game=d2, monitor_matches=[d1]) == (d2, "the game is on it")
    assert gs.choose_screen(names, monitor_matches=[d2]) == (d2, "named in the game's settings file")
    assert gs.choose_screen(names, monitor_matches=[d1, d2], mapper=d1) == (d2, "the Mapper is not on it")
    assert gs.choose_screen(names, remembered="gone") == (d1, "")
    assert gs.choose_screen([]) == ("", "")


def test_the_capture_settings_are_cleaned():
    assert gs.clean_capture({"settings_file": " %DOCUMENTS%\\x ", "screen": "", "other": 1}) == {
        "settings_file": "%DOCUMENTS%\\x"
    }


# --- The viewer's zoom ---------------------------------------------------------------------
def test_fit_zoom_and_pan():
    assert zoom.fit_scale(3840, 2160, 1280, 720) == pytest.approx(1 / 3)
    assert zoom.fit_scale(640, 360, 1280, 720) == 1.0  # never larger than 100%
    assert zoom.stepped(1.0, 1) == 1.25 and zoom.stepped(1.0, -100) == zoom.MIN_SCALE
    # The pixel under the pointer stays there.
    offset = zoom.zoom_about((0.0, 0.0), (640, 360), 0.5, 1.0)
    assert offset == (-640.0, -360.0)  # image pixel (1280, 720) was at 640,360 and still is
    # Kept covering the view, or centred where it is smaller.
    assert zoom.clamp_offset((50, -9999), 3840, 2160, 1.0, 1280, 720) == (0.0, 720 - 2160)
    assert zoom.clamp_offset((0, 0), 640, 360, 1.0, 1280, 720) == (320.0, 180.0)
    assert zoom.percent_text(0.333) == "33%"


# --- v108.191: pages of a series as a set ----------------------------------------
def test_pages_of_a_set_are_kept_and_labelled():
    first = ni.new_image(PNG + b"1", "Movement tab", set_id="a1b2c3d4", page=1, taken="2026-11-23 19:30")
    second = ni.new_image(PNG + b"2", "Movement tab", set_id="a1b2c3d4", page=2, taken="2026-11-23 19:30")
    alone = ni.new_image(PNG + b"3", "Audio", taken="2026-11-23 19:31")
    images = [first, alone, second]
    assert ni.clean_images(images) == images  # set and page are kept
    assert ni.set_pages(images, second) == [first, second] and ni.set_pages(images, alone) == [alone]
    assert ni.image_label(second, images) == "2026-11-23 19:30 — Movement tab — page 2 of 2"
    assert ni.image_label(second) == "2026-11-23 19:30 — Movement tab — page 2"
    assert ni.page_text(alone, images) == ""
    bad = dict(first, set="NOT-HEX!", page=0)
    assert "set" not in ni.clean_image(bad) and "page" not in ni.clean_image(bad)
    assert ni.new_image(PNG, set_id="zz", page=1).get("set") is None


def test_a_new_set_replaces_the_whole_old_set():
    old = [ni.new_image(PNG + bytes([n]), "Movement tab", set_id="0000aaaa", page=n) for n in (1, 2, 3)]
    other = ni.new_image(PNG + b"x", "Audio")
    new = [ni.new_image(PNG + bytes([10 + n]), "movement tab", set_id="0000bbbb", page=n) for n in (1, 2)]
    merged, report = ni.merge_images([other] + old, new, replace_same_caption=True)
    assert [(i["caption"], i.get("set"), i.get("page")) for i in merged] == [
        ("Audio", None, None),
        ("movement tab", "0000bbbb", 1),
        ("movement tab", "0000bbbb", 2),
    ]
    assert report == {"added": 0, "replaced": 2, "skipped": 0, "full": 0}
    # The very same set again: nothing replaced, nothing doubled.
    again, report = ni.merge_images(merged, new, replace_same_caption=True)
    assert again == merged and report["skipped"] == 2


# --- v108.193: the Profile pop-up's names ----------------------------------------------
def test_the_profile_popup_names_programs():
    from spnav_mapper.win32 import target_menu_labels

    entries = [
        ("Call of Duty", "Call of Duty® HQ"),
        ("Notepad++", "notes.txt - Notepad++"),
        ("Notepad++", "todo.txt - Notepad++"),
        ("", "Some Window"),
        ("", ""),
        ("Brave", "brave"),
    ]
    assert target_menu_labels(entries) == [
        "Call of Duty",
        "Notepad++ — notes.txt - Notepad++",
        "Notepad++ — todo.txt - Notepad++",
        "Some Window",
        "App",
        "Brave",
    ]
    assert target_menu_labels([("Game\u200b", " Main \n window "), ("game", "Lobby")]) == [
        "Game — Main window",
        "game — Lobby",
    ]


# --- v108.194: the game's settings folder as a ZIP in the profile ------------------------
def _players(tmp_path):
    folder = tmp_path / "players"
    (folder / "1234567890").mkdir(parents=True)
    (folder / "s.1.0.cod26.txt").write_bytes(MW4.encode())
    (folder / "1234567890" / "g.cod26.1.0.l.txt").write_text("FOV = 100\n")
    (folder / "crash.dmp").write_bytes(b"x" * 10)
    (folder / "game.log").write_text("log")
    (folder / ".spnav-123.tmp").write_text("mine")
    return folder


def test_a_backup_keeps_the_settings_and_names_the_zip(tmp_path):
    from datetime import datetime

    from spnav_mapper import game_files as gf

    folder = _players(tmp_path)
    when = datetime(2026, 11, 24, 12, 50)
    entry, skipped = gf.new_backup(
        str(folder), "%LOCALAPPDATA%\\players", "MW4: BO6/Main", pc="abc", when=when
    )
    assert (
        entry["name"] == "MW4_ BO6_Main_2026-11-24.zip"
    )  # the profile's name and the day, a valid file name
    assert (entry["saved"], entry["pc"], entry["files"]) == ("2026-11-24 12:50", "abc", 2)
    assert sorted(name for name, _why in skipped) == [".spnav-123.tmp", "crash.dmp", "game.log"]
    assert sorted(gf.zip_members(gf.backup_bytes(entry))) == [
        "1234567890/g.cod26.1.0.l.txt",
        "s.1.0.cod26.txt",
    ]
    assert gf.clean_backup(entry) == entry and gf.clean_backup({"data": "bm90IGEgemlw"}) is None
    assert gf.summary(entry).startswith(
        "MW4_ BO6_Main_2026-11-24.zip · 2 files · 1 KB · saved 2026-11-24 12:50"
    )
    assert gf.zip_name("", when) == "profile_2026-11-24.zip"
    with pytest.raises(ValueError):
        gf.new_backup(str(tmp_path / "missing"), "", "x")


def test_compare_and_restore(tmp_path):
    from spnav_mapper import game_files as gf

    folder = _players(tmp_path)
    entry, _ = gf.new_backup(str(folder), "", "MW4", pc="abc")
    data = gf.backup_bytes(entry)
    assert gf.compare(data, str(folder)) == {"changed": [], "only_backup": [], "only_now": [], "same": 2}
    settings = folder / "s.1.0.cod26.txt"
    settings.write_bytes(MW4.replace("Fullscreen //", "Windowed //", 1).encode())
    (folder / "1234567890" / "g.cod26.1.0.l.txt").unlink()
    (folder / "extra.txt").write_text("new")
    result = gf.compare(data, str(folder))
    assert result["changed"][0][0] == "s.1.0.cod26.txt" and result["changed"][0][1][0].startswith(
        "- DisplayMode@"
    )
    assert result["only_backup"] == ["1234567890/g.cod26.1.0.l.txt"] and result["only_now"] == ["extra.txt"]
    done = gf.restore(data, str(folder), str(tmp_path / "kept"), "MW4_before.zip")
    assert done["ok"] and done["written"] == 2 and done["message"] == "2 files put back"
    assert settings.read_bytes() == MW4.encode() and (folder / "extra.txt").read_text() == "new"
    before = gf.zip_members((tmp_path / "kept" / "MW4_before.zip").read_bytes())
    assert b"Windowed //" in before["s.1.0.cod26.txt"]  # the files as they were before
    again = gf.restore(data, str(folder), str(tmp_path / "kept"), "MW4_before2.zip")
    assert again["written"] == 0 and again["message"] == "the game's files were already as in the backup"


def test_the_backup_menu_stays_inside_the_app():
    # v108.220: under the button; at the app's right edge it ends at the button's right edge.
    from spnav_mapper.tip_place import menu_left

    assert menu_left(100, 180, 300, 0, 1000) == 100  # room: under the button's left edge
    assert menu_left(900, 990, 300, 0, 1000) == 690  # it would pass the right edge
    assert menu_left(900, 1100, 300, 0, 1000) == 700  # the button itself past it: the app's edge
    assert menu_left(50, 120, 500, 100, 400) == 100  # wider than the room: from the app's left


def test_settings_are_read_from_each_games_file():
    # v108.219: key, value (no quotes, no // comment) and the comment line above, for each format.
    from spnav_mapper import game_changes as gc

    assert gc.read_settings(MW4) == [
        ("DisplayMode@0", "Fullscreen", "Fullscreen mode"),
        ("Monitor@0", "ASUS VG32VQR", "Monitor name of the monitor used to display the game"),
        ("PreferredDisplayMode@0", "Fullscreen borderless window", "Fullscreen mode preference"),
    ]
    assert gc.read_settings(MWIII)[0] == ("DisplayMode:0.0", "Fullscreen", "Fullscreen mode")
    assert gc.read_settings(COLD_WAR)[0][:2] == ("fullscreen_mode", "1")
    assert gc.read_settings(VANGUARD) == [("DisplayMode", "Fullscreen", "Fullscreen mode")]
    assert gc.read_settings(MW2019) == [("seta x", "1", ""), ("setcl -1492172900", "Fullscreen", "")]
    assert gc.read_settings(BF4)[2] == ("GstRender.FullscreenRefreshRate", "164.554", "")
    ini = '[Graphics]\nrender_scale = "100" // percent\nname = "a // b"\n\n[Audio]\nvolume=80\nvolume=90\n'
    assert gc.read_settings(ini) == [
        ("[Graphics] render_scale", "100", ""),
        ("[Graphics] name", "a // b", ""),  # a // inside quotes is part of the value
        ("[Audio] volume", "80", ""),
        ("[Audio] volume #2", "90", ""),
    ]
    # Names: the game's description with the key, or the key as words.
    assert gc.setting_name("DisplayMode@0", "Fullscreen mode") == "Fullscreen mode (DisplayMode)"
    assert gc.setting_name("fullscreen_mode", "0 - Windowed, 1 - Fullscreen") == "Fullscreen mode"
    assert gc.setting_name("VideoMemoryScale@0", "") == "Video memory scale"
    assert gc.key_words("ShowFPSCounter") == "Show FPS counter"
    assert gc.short_key("Resolution@1;3;4") == "Resolution #1"
    long = gc.setting_name(
        "Monitor@0", "Monitor name of the monitor used to display the game, and a good deal more than that"
    )
    assert long.endswith("… (Monitor)") and len(long) <= gc.LABEL_MAX


def test_game_changes_list_only_the_settings_that_changed(tmp_path):
    # v108.219: Backup ▾ > View Game Changes since backup.
    from spnav_mapper import game_changes as gc
    from spnav_mapper import game_files as gf

    folder = _players(tmp_path)
    entry, _ = gf.new_backup(str(folder), "", "MW4", pc="abc")
    data = gf.backup_bytes(entry)
    same = gc.setting_changes(data, str(folder))
    assert same["files"] == [] and same["same"] == 2
    # v108.220: "No Changes" when none.
    assert (
        gc.changes_text(same, "2026-12-03 10:00") == "Since the backup saved 2026-12-03 10:00:\n\nNo Changes"
    )
    # The resolution of the example, a new setting, one gone, a file only now, comments changed.
    settings = folder / "s.1.0.cod26.txt"
    now = MW4.replace("ASUS VG32VQR", "DELL U2723QE").replace(
        "// Fullscreen mode\r\n", "// Fullscreen mode!\r\n"
    )
    now = now.replace("Fullscreen // one of Windowed", "Windowed // one of Windowed", 1)
    now += "// Window resolution\r\nResolution@0;9;9 = 2560 x 1440\r\n"
    settings.write_bytes(now.encode())
    (folder / "1234567890" / "g.cod26.1.0.l.txt").write_text(
        "FOV = 100 // the field of view, changed comment\n"
    )
    (folder / "extra.txt").write_text("new")
    result = gc.setting_changes(data, str(folder))
    ((name, changes),) = result["files"]
    assert name == "s.1.0.cod26.txt"
    assert changes["changed"] == [
        ("Fullscreen mode! (DisplayMode)", "Fullscreen", "Windowed"),
        ("Monitor name of the monitor used to display the game (Monitor)", "ASUS VG32VQR", "DELL U2723QE"),
    ]
    assert changes["new"] == [("Window resolution (Resolution)", "2560 x 1440")] and changes["gone"] == []
    assert result["unchanged_files"] == ["1234567890/g.cod26.1.0.l.txt"]  # only its comment changed
    assert result["only_now"] == ["extra.txt"] and gc.counts(result) == (2, 1, 0)
    text = gc.changes_text(result, "2026-12-03 10:00")
    lines = text.splitlines()
    assert lines[0] == "Since the backup saved 2026-12-03 10:00:"
    assert "2 settings changed, 1 new, 0 gone." in lines
    head = next(line for line in lines if line.strip().startswith("Setting") and "In the backup" in line)
    row = next(line for line in lines if "(Monitor)" in line)
    assert row.index("ASUS VG32VQR") == head.index("In the backup") and row.index("DELL") == head.index("Now")
    assert "    New since the backup:" in lines
    # v108.220: no files named, as Compare does: no file names, folder, or files added or gone.
    assert not any(n in text for n in ("s.1.0.cod26", "g.cod26", "extra.txt", ".txt", "players", "file"))
    # Only files added or gone, or a comment changed: No Changes.
    files_only = dict(result, files=[])
    assert gc.changes_text(files_only).endswith("\n\nNo Changes")
    # A file that is not text: changed, its settings not listed.
    binary = gc.file_changes(b"\x00\x01", b"\x00\x02")
    assert binary["binary"] and not binary["changed"]
    # A setting gone from the file now.
    gone = gc.file_changes(b"a = 1\nb = 2\n", b"a = 1\n")
    assert gone["gone"] == [("B", "2")] and gone["changed"] == []


def test_a_zip_that_would_write_outside_the_folder_is_refused(tmp_path):
    import io
    import zipfile

    from spnav_mapper import game_files as gf

    for bad in ("../evil.txt", "/abs.txt", "C:/x.txt", "a/../../b.txt", "a\\b.txt"):
        assert not gf.safe_member(bad), bad
    assert gf.safe_member("1234567890/g.txt")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../evil.txt", "x")
    result = gf.restore(buffer.getvalue(), str(tmp_path / "players"), str(tmp_path / "kept"), "b.zip")
    assert not result["ok"] and "outside the game's folder" in result["message"]
    assert not (tmp_path / "evil.txt").exists()


def test_the_pc_mark():
    from spnav_mapper import game_files as gf

    assert gf.pc_mark("guid-1") == gf.pc_mark("guid-1") != gf.pc_mark("guid-2")
    assert len(gf.this_pc()) == 12


def test_the_note_keeps_when_it_was_saved(tmp_path):
    # v108.195: "saved" is written with the note when known, kept by a write that does not give it,
    # and stamped when images are copied into another profile's note.
    import datetime

    when = profile_note.note_saved_now(datetime.datetime(2020, 11, 25, 14, 5))
    assert when == "2020-11-25 14:05"
    assert profile_note.note_to_config("Bind Prone", False, saved=when) == {
        "text": "Bind Prone",
        "important": False,
        "saved": when,
    }
    assert profile_note.note_to_config("", False, saved=when) is None  # no note: no date
    assert profile_note.note_saved_from_config({"note": {"text": "x", "saved": when}}) == when
    assert profile_note.note_saved_from_config({"note": "by hand"}) == ""
    assert profile_note.note_saved_from_config({"note": {"text": "x", "saved": 5}}) == ""
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"axes": {}}))
    profile_note.write_note_to_profile(str(path), "Bind Prone", True, str(tmp_path / "b"), saved=when)
    assert json.loads(path.read_text())["note"]["saved"] == when
    profile_note.write_note_to_profile(str(path), "Bind Prone and Crouch", True, str(tmp_path / "b"))
    assert json.loads(path.read_text())["note"]["saved"] == when  # kept
    image = ni.new_image(b"\x89PNG\r\n\x1a\nzz", "Movement tab", 4, 3)
    profile_note.copy_images_to_profile(str(path), [image], str(tmp_path / "b"))
    assert json.loads(path.read_text())["note"]["saved"] != when  # its note changed now


# --- v108.197: Image Capture's cut, and the captions' ticker ---------------------------------
def test_a_print_screen_of_the_whole_desktop_is_cut_to_the_chosen_monitor():
    rects = [(0, 0, 2560, 1440), (2560, 0, 3840, 2160)]
    # The whole desktop (both monitors, 6400 × 2160): the second monitor's part.
    assert ni.desktop_part(6400, 2160, rects, rects[1]) == (2560, 0, 3840, 2160)
    assert ni.desktop_part(6400, 2160, rects, rects[0]) == (0, 0, 2560, 1440)
    # A monitor to the left (negative x): measured from the desktop's own corner.
    left = [(-1920, 0, 1920, 1080), (0, 0, 2560, 1440)]
    assert ni.desktop_part(4480, 1440, left, left[0]) == (0, 0, 1920, 1080)
    # Device pixels at 150%: the same parts, scaled.
    assert ni.desktop_part(9600, 3240, rects, rects[1], (1.0, 1.5)) == (3840, 0, 5760, 3240)
    # A window (Alt+Print Screen) or a region, or one monitor alone: kept as it is.
    assert ni.desktop_part(1600, 900, rects, rects[1]) is None
    assert ni.desktop_part(2560, 1440, rects[:1], rects[0]) is None


def test_a_long_caption_waits_then_moves_and_comes_round_again():
    ticker = ni.Ticker()
    for _ in range(ni.PAUSE_MS // ni.TICK_MS):  # it waits at its start
        assert ticker.step(100) == 0
    assert [ticker.step(100) for _ in range(3)] == [1, 2, 3]
    for _ in range(97):  # to 100: one text and its gap
        ticker.step(100)
    assert (ticker.offset, ticker.pause) == (0, ni.PAUSE_MS)  # round again: at its start, waiting


def test_captions_are_typed_up_to_120_characters():
    # v108.200: 120 characters (40 from v108.197; 80 kept before).
    assert ni.CAPTION_TYPED == 120 and ni.CAPTION_MAX == 120
    long = "x" * 120
    assert ni.clean_caption(long) == long and ni.clean_caption(long + "yz") == long


def test_sets_are_put_right():
    # v108.200: each set's pages together where its first page is, in page order, numbered again;
    # a set of one, an image on its own; renumber=False only puts the pages together.
    a = {"data": "a", "set": "aaaa", "page": 2}
    b = {"data": "b"}
    c = {"data": "c", "set": "aaaa", "page": 5}
    d = {"data": "d", "set": "bbbb", "page": 3}
    e = {"data": "e", "set": "aaaa", "page": 1}
    images = [a, b, c, d, e]
    ni.tidy_sets(images, renumber=False)
    assert [i["data"] for i in images] == ["e", "a", "c", "b", "d"] and c["page"] == 5
    ni.tidy_sets(images)
    assert [(i["data"], i.get("page")) for i in images] == [
        ("e", 1),
        ("a", 2),
        ("c", 3),
        ("b", None),
        ("d", None),
    ]
    assert "set" not in d
    assert ni.next_page(images, "aaaa") == 4 and ni.next_page(images, "cccc") == 1
    assert [(sid, len(pages)) for sid, pages in ni.set_ids(images)] == [("aaaa", 3)]
