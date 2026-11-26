#!/usr/bin/env python3
"""Host checks for pre-League event gates; never opens a ROM or save file."""
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "res/field/scripts"


def function(source, name):
    start = re.search(r"^[\w *]+\b" + name + r"\([^;]*?\)\s*\{", source, re.M).start()
    brace = source.index("{", start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


def script(name):
    return (SCRIPTS / ("scripts_" + name + ".s")).read_text(encoding="utf-8")


def main():
    encounter = r"^[[:space:]]+(StartLegendaryBattle|StartFatefulEncounter|StartGiratinaOriginBattle|ActivateRoamingPokemon)[[:space:]]"
    baseline = subprocess.run(["git", "grep", "-n", "-E", encounter, "HEAD", "--", "res/field/scripts"],
                              check=True, capture_output=True, text=True, cwd=ROOT).stdout.splitlines()
    native = sorted((line.split(":", 3)[1], line.split(":", 3)[3].strip()) for line in baseline)
    current = []
    for path in SCRIPTS.glob("*.s"):
        for command in re.findall(r"^\s+((?:StartLegendaryBattle|StartFatefulEncounter|StartGiratinaOriginBattle|ActivateRoamingPokemon)\s+[^\n]+)", path.read_text(encoding="utf-8"), re.M):
            current.append((path.relative_to(ROOT).as_posix(), command.strip()))
    assert sorted(current) == native, "Native encounter location/species/level/activation inventory changed"
    scrcmd = (ROOT / "src/scrcmd.c").read_text(encoding="utf-8")
    game = (ROOT / "src/run_game.c").read_text(encoding="utf-8")
    items = (ROOT / "src/item_use_functions.c").read_text(encoding="utf-8")
    # Compile the actual C guards with deliberately independent badge, Dex,
    # inventory and distribution fixtures, including unsuccessful item claims.
    source = r'''
#include <assert.h>
#include <stdio.h>
typedef unsigned short u16;
typedef unsigned char u8;
typedef int BOOL;
#define TRUE 1
#define FALSE 0
enum { HEAP_ID_FIELD2, FLAG_WOKE_UP_CANALAVE_CITY_SAILOR_ELDRITCH_HOUSE_LITTLE_BOY,
       VAR_EXITED_DISTORTION_WORLD_STATE };
enum DistributionEvent { DISTRIBUTION_EVENT_DARKRAI, DISTRIBUTION_EVENT_SHAYMIN,
                         DISTRIBUTION_EVENT_ARCEUS };
enum { ITEM_MEMBER_CARD, ITEM_OAKS_LETTER, ITEM_AZURE_FLUTE };
enum ItemUseCheckResult { ITEM_USE_CANNOT_USE_GENERIC, ITEM_USE_CAN_USE };
typedef struct { unsigned flags; u16 distortion; unsigned distribution, bag; } VarsFlags;
typedef VarsFlags SaveData;
typedef struct { SaveData *saveData; } FieldSystem;
typedef struct { FieldSystem *fieldSystem; int mapHeaderID; } ItemUseContext;
typedef struct { u16 result; } ScriptContext;
static unsigned allowedMap;
static VarsFlags *SaveData_GetVarsFlags(SaveData *save) { return save; }
static SaveData *SaveData_GetBag(SaveData *save) { return save; }
static BOOL VarsFlags_CheckFlag(VarsFlags *vars, int flag) {
    assert(flag == FLAG_WOKE_UP_CANALAVE_CITY_SAILOR_ELDRITCH_HOUSE_LITTLE_BOY);
    return (vars->flags & 1) != 0;
}
static u16 *VarsFlags_GetVarAddress(VarsFlags *vars, int var) {
    assert(var == VAR_EXITED_DISTORTION_WORLD_STATE); return &vars->distortion;
}
static BOOL Bag_CanRemoveItem(SaveData *save, u16 item, int count, int heap) {
    assert(item < 3 && count == 1 && heap == HEAP_ID_FIELD2);
    return (save->bag & (1U << item)) != 0;
}
static void SystemVars_SetDistributionEventMagic(VarsFlags *vars, enum DistributionEvent event) {
    vars->distribution |= 1U << event;
}
static BOOL SystemVars_CheckDistributionEvent(VarsFlags *vars, enum DistributionEvent event) {
    return (vars->distribution & (1U << event)) != 0;
}
static BOOL MapHeader_IsAzureFluteAllowed(int map) { return map == (int)allowedMap; }
static u16 *ScriptContext_GetVarPointer(ScriptContext *ctx) { return &ctx->result; }
'''
    source += "\n".join([
        function(game, "RunGame_EventPrerequisites"),
        function(game, "RunGame_EventOffer"),
        function(items, "CanUseAzureFlute"),
        function(scrcmd, "ScrCmd_CheckPartyHasFatefulEncounterRegigigas"),
    ])
    maps = (ROOT / "generated/map_headers.txt").read_text(encoding="utf-8").splitlines()
    pairs = [("IRON_ISLAND_IRON_RUINS", "IRON_RUINS"), ("MT_CORONET_ICEBERG_RUINS", "ICEBERG_RUINS"),
             ("ROUTE_228_ROCK_PEAK_RUINS", "ROCK_PEAK_RUINS")]
    source += "\nenum {" + ",".join("MAP_HEADER_" + name + "=" + str(maps.index("MAP_HEADER_" + name))
                                      for pair in pairs for name in pair) + "};\n"
    source += function((ROOT / "include/run_event_items.h").read_text(encoding="utf-8"), "RunEventItems_OriginalMap")
    source += r'''
int main(void) {
    for (u16 map = 0; map < 2000; map++) {
        u16 expected = map == MAP_HEADER_IRON_RUINS ? MAP_HEADER_IRON_ISLAND_IRON_RUINS
            : map == MAP_HEADER_ICEBERG_RUINS ? MAP_HEADER_MT_CORONET_ICEBERG_RUINS
            : map == MAP_HEADER_ROCK_PEAK_RUINS ? MAP_HEADER_ROUTE_228_ROCK_PEAK_RUINS : map;
        assert(RunEventItems_OriginalMap(map) == expected);
    }
    for (unsigned flags = 0; flags < 256; flags++) {
        for (u8 event = 0; event < 4; event++) {
            for (unsigned bag = 0; bag < 8; bag++) {
                for (unsigned distribution = 0; distribution < 8; distribution++) {
                    SaveData save = {flags, 0, distribution, bag};
                    BOOL eligible = event < 3 && (event != 0 || (flags & 1));
                    BOOL hasItem = event < 3 && (bag & (1U << event));
                    assert(RunGame_EventOffer(&save, event, FALSE)
                        == (eligible && !hasItem && !(distribution & (1U << event))));
                    assert(save.distribution == (distribution | (eligible && hasItem ? 1U << event : 0)));
                    assert(RunGame_EventOffer(&save, event, TRUE) == (eligible && hasItem));
                    assert(save.bag == bag && save.flags == flags && save.distortion == 0);
                }
            }
        }
    }
    for (u16 distortion = 0; distortion < 5; distortion++) {
        for (unsigned distribution = 0; distribution < 8; distribution++) {
            for (unsigned map = 0; map < 2; map++) {
                SaveData save = {0, distortion, distribution, 0};
                FieldSystem field = {&save};
                ItemUseContext ctx = {&field, (int)map};
                allowedMap = 1;
                assert(CanUseAzureFlute(&ctx) == (distortion >= 2 && (distribution & 4) && map
                    ? ITEM_USE_CAN_USE : ITEM_USE_CANNOT_USE_GENERIC));
            }
        }
    }
    ScriptContext ctx = {0};
    assert(!ScrCmd_CheckPartyHasFatefulEncounterRegigigas(&ctx) && ctx.result == TRUE);
    puts("PASS: actual C event offers (65,536 combinations), no premature receipt flags, flute story/map guards and Regi entrance opcode");
    return 0;
}
'''
    compiler = shutil.which("gcc")
    assert compiler, "Host GCC is required"
    directory = ROOT / "build/run-engine-tests"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="preleague-", dir=directory) as temporary:
        work = Path(temporary)
        path, executable = work / "events.c", work / "events.exe"
        path.write_text(source, encoding="utf-8")
        subprocess.run([compiler, "-std=c99", "-Wall", "-Wextra", "-Werror", "-O2", str(path), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    # Audit every layer of each native access chain, rather than only the
    # battle command. Caught/puzzle/story conditions must survive the unlock.
    for name, species in [("iron_ruins", "REGISTEEL"), ("iceberg_ruins", "REGICE"), ("rock_peak_ruins", "REGIROCK")]:
        text = script(name)
        assert "FLAG_GAME_COMPLETED" not in text
        assert "RUINS_STATE_CAUGHT_REGI" in text and "ActivateRegiRuinsDot" in text
        assert "RUINS_STATE_ACTIVATED_STATUE" in text
        assert "StartLegendaryBattle SPECIES_" + species + ", 30" in text
    for name in ["snowpoint_city", "stark_mountain_room_3", "canalave_city", "canalave_city_harbor_inn",
                 "canalave_city_sailor_eldritch_house", "newmoon_island_forest", "flower_paradise", "route_224"]:
        text = script(name)
        assert "FLAG_GAME_COMPLETED" not in text and "GetNationalDexEnabled" not in text and "CheckGameCompleted" not in text, name
    assert "FLAG_WOKE_UP_CANALAVE_CITY_SAILOR_ELDRITCH_HOUSE_LITTLE_BOY" in script("canalave_city_harbor_inn")
    assert "FLAG_TALKED_TO_BATTLEGROUND_BUCK" in script("stark_mountain_room_3")
    assert "FLAG_CAUGHT_HEATRAN" in script("stark_mountain_room_3")
    assert "GetNationalDexEnabled" not in script("fight_area")
    assert "GetNationalDexEnabled" not in script("victory_road_1f")
    for name in ["spear_pillar", "spear_pillar_dialga", "spear_pillar_palkia"]:
        text = script(name)
        assert "VAR_EXITED_DISTORTION_WORLD_STATE, 2," in text
        assert "CheckGameCompleted" not in text and "GetNationalDexEnabled" not in text
        assert "FLAG_CAUGHT_ARCEUS" in text and "ITEM_AZURE_FLUTE" in text
    assert "VAR_EXITED_DISTORTION_WORLD_STATE, 2," in script("celestic_town_north_house")
    common = script("common").split("CommonScript_AskUseAzureFlute:")[1].split("CommonScript_DontUseAzureFlute:")[0]
    assert "VAR_EXITED_DISTORTION_WORLD_STATE, 2," in common
    assert "CheckGameCompleted" not in common and "GetNationalDexEnabled" not in common
    assert "InitScriptEntry_OnTransition 2" in script("init_eterna_city_south_house")
    assert "ClearFlag FLAG_HIDE_ETERNA_CITY_SOUTH_HOUSE_PROF_OAK" in script("eterna_city_south_house")
    for rule in [6, 7, 8, 9, 10, 11]:
        assert "GetRunRule " + str(rule) + ", VAR_RESULT" in script("eterna_city_south_house")
    for original, puzzle in pairs:
        def events(name):
            return json.loads((ROOT / "res/field/events" / ("events_" + name.lower() + ".json")).read_text(encoding="utf-8"))
        native, accessible = events(original), events(puzzle)
        assert native["object_events"] == accessible["object_events"], (original, "Pickup/flag/local ID changed")
        assert accessible["bg_events"][-1:] == native["bg_events"], (original, "Hidden pickup changed")
    # Inspect the real native terrain bitmaps, not a mock map: the relocated
    # pickups must be reachable from the existing entrance in each variant.
    for matrix in [284, 286, 288]:
        name = json.loads((ROOT / "res/field/matrices" / ("map_matrix_" + str(matrix) + ".json")).read_text(encoding="utf-8"))["maps"][0][0]
        raw = (ROOT / "res/field/maps/data" / ("map_data_" + name.removeprefix("MAP_") + ".bin")).read_bytes()
        assert struct.unpack_from("<I", raw)[0] == 2048
        terrain = struct.unpack_from("<1024H", raw, 16)
        def reachable(blocked):
            found, pending = {(7, 12)}, [(7, 12)]
            while pending:
                x, z = pending.pop()
                for pos in [(x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)]:
                    nx, nz = pos
                    if 0 <= nx < 32 and 0 <= nz < 32 and pos not in found and pos not in blocked and not terrain[nz * 32 + nx] & 0x8000:
                        found.add(pos)
                        pending.append(pos)
            return found
        room = json.loads((ROOT / "res/field/events" / ("events_" + pairs[[284, 286, 288].index(matrix)][1].lower() + ".json")).read_text(encoding="utf-8"))
        ball = room["object_events"][0]
        before = reachable({(ball["x"], ball["z"])})
        assert any((ball["x"] + dx, ball["z"] + dz) in before for dx, dz in [(-1, 0), (1, 0), (0, -1), (0, 1)])
        after = reachable(set())
        for hidden in room["bg_events"][-1:]:
            assert any((hidden["x"] + dx, hidden["z"] + dz) in after for dx, dz in [(-1, 0), (1, 0), (0, -1), (0, 1)])
    for name in ["scrcmd_item", "script_manager"]:
        assert "RunEventItems_OriginalMap(fieldSystem->location->mapHeaderID)" in (ROOT / "src" / (name + ".c")).read_text(encoding="utf-8")
    for name in ["iron_ruins", "iceberg_ruins", "rock_peak_ruins", "snowpoint_city", "fight_area",
                 "stark_mountain_room_3", "canalave_city", "canalave_city_harbor_inn", "canalave_city_sailor_eldritch_house",
                 "spear_pillar", "spear_pillar_dialga", "spear_pillar_palkia", "eterna_city_south_house"]:
        text = script(name)
        labels = re.findall(r"^(\w+):", text, re.M)
        assert len(labels) == len(set(labels)), name
        targets = re.findall(r"^\s+(?:GoTo\w*|Call(?:If\w*)?|ApplyMovement)\s+[^\n]*?(\w+)\s*$", text, re.M)
        assert set(targets) <= set(labels), (name, set(targets) - set(labels))
    print("PASS: native entrance/quest gate audit, caught flags, puzzles, appended Oak entry and script branch targets")
    print("PASS: all six native ruin pickups/flags retained; actual C map aliases preserve seeded item keys and leave other maps unchanged")
    print("PASS: complete native scripted/roaming encounter inventory unchanged; no new encounters or level changes")
    print("PASS: all retained ruin pickups reachable in the native terrain collision bitmaps (graphics/ARM not simulated)")
    print("NOT TESTED: ARM script execution, map graphics, physical saves or emulator gameplay")


if __name__ == "__main__":
    main()
