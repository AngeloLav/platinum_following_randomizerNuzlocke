#!/usr/bin/env python3
"""Exercise actual roaming battle adapters with host fixtures, without saves."""
import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from check_preleague_events import function

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    compiler = shutil.which(parser.parse_args().cc)
    assert compiler, "Host C compiler required"
    wild = (ROOT / "src/overlay006/wild_encounters.c").read_text(encoding="utf-8")
    after = (ROOT / "src/overlay006/roamer_after_battle.c").read_text(encoding="utf-8")
    header = (ROOT / "include/struct_defs/special_encounter.h").read_text(encoding="utf-8")
    roamer = re.search(r"typedef struct Roamer \{.*?\} Roamer;", header, re.S)[0]
    source = r'''
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include "run_roamer.h"
typedef int BOOL;
#define TRUE 1
#define FALSE 0
#define GF_ASSERT(x) assert(x)
enum { HEAP_ID_FIELD1, RUN_SOURCE_STATIC = 1 };
enum { MON_DATA_SPECIES, MON_DATA_MAX_HP, MON_DATA_HP, MON_DATA_OT_ID, MON_DATA_STATUS };
enum { ROAMER_DATA_SPECIES, ROAMER_DATA_LEVEL, ROAMER_DATA_IVS, ROAMER_DATA_PERSONALITY,
       ROAMER_DATA_STATUS, ROAMER_DATA_CURRENT_HP };
enum { BATTLE_TYPE_ROAMER = 32, BATTLE_RESULT_WIN = 1, BATTLE_RESULT_CAPTURED_MON = 4,
       ROAMER_STATE_DEFEATED = 2, ROAMER_STATE_CAPTURED = 1 };
'''
    source += roamer + r'''
typedef struct { Roamer roamers[ROAMING_SLOT_MAX]; } SpecialEncounter;
typedef struct { SpecialEncounter encounters; u16 flaggedSpecies, flaggedState; unsigned updates; } SaveData;
typedef struct { u16 species, hp, maxHP, level; u32 ivs, personality, trainerID, status; } Pokemon;
typedef struct { Pokemon mon; } Party;
typedef struct { int mapHeaderID; } Location;
typedef struct { SaveData *saveData; Location *location; } FieldSystem;
typedef struct { SaveData *saveData; Party *parties[4]; u32 battleType, resultMask, runEventKey; u8 runEncounterSource; } FieldBattleDTO;
static Pokemon scratch;
static unsigned busy, randomize, writes, moves;
static u16 maximum(u16 species, u8 level, u32 ivs) { return 100 + species % 113 * 2 + level + (ivs & 31); }
static Pokemon *Pokemon_New(int heap) { assert(heap == HEAP_ID_FIELD1 && !busy); busy = 1; return &scratch; }
static void Heap_Free(Pokemon *mon) { assert(mon == &scratch && busy); busy = 0; }
static void Pokemon_InitAndCalcStats(Pokemon *mon, u16 species, u8 level, u32 ivs, u32 pid) {
    memset(mon, 0, sizeof(*mon)); mon->species = species; mon->level = level;
    mon->ivs = ivs; mon->personality = pid; mon->hp = mon->maxHP = maximum(species, level, ivs);
}
static u32 Pokemon_GetValue(Pokemon *mon, int data, void *unused) {
    assert(!unused);
    switch (data) { case MON_DATA_SPECIES: return mon->species; case MON_DATA_HP: return mon->hp;
    case MON_DATA_MAX_HP: return mon->maxHP; case MON_DATA_STATUS: return mon->status; default: assert(0); return 0; }
}
static void Pokemon_SetValue(Pokemon *mon, int data, const void *value) {
    switch (data) { case MON_DATA_HP: mon->hp = *(const u16 *)value; break;
    case MON_DATA_OT_ID: mon->trainerID = *(const u32 *)value; break;
    case MON_DATA_STATUS: mon->status = *(const u32 *)value; break; default: assert(0); }
}
static BOOL Party_AddPokemon(Party *party, Pokemon *mon) { party->mon = *mon; return TRUE; }
static Pokemon *Party_GetPokemonBySlotIndex(Party *party, int slot) { assert(slot == 0); return &party->mon; }
static SpecialEncounter *SaveData_GetSpecialEncounters(SaveData *save) { return &save->encounters; }
static SaveData *SaveData_GetVarsFlags(SaveData *save) { return save; }
static Roamer *SpecialEncounter_GetRoamer(SpecialEncounter *enc, u8 slot) { assert(slot < ROAMING_SLOT_MAX); return &enc->roamers[slot]; }
static BOOL SpecialEncounter_IsRoamerActive(SpecialEncounter *enc, u8 slot) { return enc->roamers[slot].active; }
static u32 Roamer_GetData(Roamer *mon, int data) {
    switch (data) { case ROAMER_DATA_SPECIES: return mon->species; case ROAMER_DATA_LEVEL: return mon->level;
    case ROAMER_DATA_IVS: return mon->ivs; case ROAMER_DATA_PERSONALITY: return mon->personality;
    case ROAMER_DATA_STATUS: return mon->status; case ROAMER_DATA_CURRENT_HP: return mon->currentHP;
    default: assert(0); return 0; }
}
static void Roamer_SetData(Roamer *mon, int data, u32 value) {
    writes++;
    switch (data) { case ROAMER_DATA_SPECIES: mon->species = value; break;
    case ROAMER_DATA_STATUS: mon->status = value; break; case ROAMER_DATA_CURRENT_HP: mon->currentHP = value; break; default: assert(0); }
}
static void SpecialEncounter_ZeroRoamerData(Roamer **mon) { memset(*mon, 0, sizeof(**mon)); }
static void SystemVars_SetRoamingSpeciesState(SaveData *save, u16 species, u16 state) {
    save->updates++; save->flaggedSpecies = species; save->flaggedState = state;
}
static int SpecialEncounter_GetRoamerRouteIndex(SpecialEncounter *enc, u8 slot) { (void)enc; return slot; }
static int RoamingPokemon_GetRouteFromId(u8 id) { (void)id; return 123; }
static void RoamingPokemon_MoveToRandomMap(SpecialEncounter *enc, u8 slot) { (void)enc; (void)slot; moves++; }
static unsigned LCRNG_RandMod(unsigned bound) { assert(bound == 100); return 99; }
static u16 RunGame_RandomSpecies(unsigned source, u32 key, u32 partySlot, u16 original) {
    assert(source == RUN_SOURCE_STATIC && partySlot == 0);
    u8 slot = RunRoamer_EventSlot(key);
    assert(slot < ROAMING_SLOT_MAX && original == RunRoamer_OriginalSpecies(slot));
    /* Every enabled replacement deliberately collides to test event identity. */
    return randomize ? SPECIES_LUGIA : original;
}
'''
    source += "\n".join([
        function(wild, "AddRoamerToEnemyParty"),
        function(after, "MoveRoamersOffMap"),
        function(after, "GetBattledRoamer"),
        function(after, "RoamerAfterBattle_UpdateRoamers"),
    ])
    source += r'''
static void init(SaveData *save) {
    memset(save, 0, sizeof(*save));
    for (u8 slot = 0; slot < ROAMING_SLOT_MAX; slot++) {
        Roamer *r = &save->encounters.roamers[slot];
        r->species = RunRoamer_OriginalSpecies(slot); r->level = slot < 3 ? 50 : 60;
        r->ivs = 0x13245678U + slot; r->personality = 0xFEDC4321U + slot;
        r->currentHP = maximum(r->species, r->level, r->ivs); r->status = 3;
        r->active = slot != ROAMING_SLOT_DARKRAI;
    }
}
int main(void) {
    assert(sizeof(Roamer) == 20 && offsetof(Roamer, active) == 18);
    assert(RunRoamer_EventSlot(0) == ROAMING_SLOT_MAX);
    assert(RunRoamer_EventSlot(0x524F0100U) == ROAMING_SLOT_MAX);
    assert(RunRoamer_OriginalSpecies(ROAMING_SLOT_MAX) == SPECIES_NONE);
    unsigned cases = 0;
    for (randomize = 0; randomize < 2; randomize++) {
        for (u8 slot = 0; slot < ROAMING_SLOT_MAX; slot++) {
            if (slot == ROAMING_SLOT_DARKRAI) continue; /* unused native slot */
            for (unsigned compatible = 0; compatible < 2; compatible++) {
                for (unsigned damage = 0; damage < 3; damage++) {
                    for (unsigned outcome = 0; outcome < 3; outcome++) {
                        SaveData save; init(&save);
                        Roamer *r = &save.encounters.roamers[slot];
                        if (compatible && randomize) r->species = SPECIES_LUGIA;
                        u16 oldMax = maximum(r->species, r->level, r->ivs);
                        r->currentHP = damage == 0 ? oldMax : damage == 1 ? oldMax / 2 : 1;
                        Roamer before = *r;
                        Party enemy; memset(&enemy, 0, sizeof(enemy));
                        FieldBattleDTO battle = {&save, {NULL, &enemy, NULL, NULL}, BATTLE_TYPE_ROAMER, 0, 0, 0};
                        writes = 0;
                        AddRoamerToEnemyParty(0x87654321U, r, &battle);
                        u16 target = randomize ? SPECIES_LUGIA : RunRoamer_OriginalSpecies(slot);
                        u16 newMax = maximum(target, before.level, before.ivs);
                        u16 expectedHP = before.species == target ? before.currentHP
                            : ((u32)before.currentHP * newMax + oldMax - 1) / oldMax;
                        assert(r->species == target && r->currentHP == expectedHP);
                        assert(r->ivs == before.ivs && r->personality == before.personality && r->status == before.status);
                        assert(enemy.mon.species == target && enemy.mon.hp == expectedHP);
                        assert(enemy.mon.ivs == before.ivs && enemy.mon.personality == before.personality && enemy.mon.level == before.level);
                        assert(enemy.mon.status == 3 && enemy.mon.trainerID == 0x87654321U && !busy);
                        assert(battle.runEncounterSource == RUN_SOURCE_STATIC && battle.runEventKey == RunRoamer_EventKey(slot));
                        unsigned expectedWrites = before.species == target ? 0 : 2;
                        assert(writes == expectedWrites);
                        for (unsigned route = 0; route < 4; route++) {
                            AddRoamerToEnemyParty(0x87654321U, r, &battle);
                            assert(writes == expectedWrites && enemy.mon.hp == expectedHP); /* no repeated conversion/healing */
                        }
                        /* Force colliding active species in every other slot. */
                        for (u8 other = 0; other < ROAMING_SLOT_MAX; other++) {
                            if (other != slot && save.encounters.roamers[other].active) save.encounters.roamers[other].species = target;
                        }
                        SpecialEncounter saved = save.encounters;
                        Location location = {123}; FieldSystem field = {&save, &location};
                        enemy.mon.hp = outcome == 2 ? 0 : expectedHP;
                        enemy.mon.status = 1;
                        battle.resultMask = outcome == 1 ? BATTLE_RESULT_CAPTURED_MON : outcome == 2 ? BATTLE_RESULT_WIN : 0;
                        RoamerAfterBattle_UpdateRoamers(&field, &battle);
                        assert(save.updates == (outcome != 0));
                        if (outcome) {
                            assert(!r->active && save.flaggedSpecies == RunRoamer_OriginalSpecies(slot));
                            assert(save.flaggedState == (outcome == 1 ? ROAMER_STATE_CAPTURED : ROAMER_STATE_DEFEATED));
                        } else {
                            assert(r->active && r->currentHP == expectedHP && r->status == 1);
                        }
                        for (u8 other = 0; other < ROAMING_SLOT_MAX; other++) {
                            if (other != slot) assert(!memcmp(&save.encounters.roamers[other], &saved.roamers[other], sizeof(Roamer)));
                        }
                        /* Matching ordinary wild species, even with a forged key, must not consume a roamer. */
                        init(&save); saved = save.encounters; save.updates = 0;
                        enemy.mon.species = save.encounters.roamers[0].species;
                        battle.battleType = 0; battle.resultMask = BATTLE_RESULT_CAPTURED_MON;
                        RoamerAfterBattle_UpdateRoamers(&field, &battle);
                        assert(!memcmp(&saved, &save.encounters, sizeof(saved)) && !save.updates);
                        battle.battleType = BATTLE_TYPE_ROAMER; battle.runEventKey = 0x12345678U;
                        RoamerAfterBattle_UpdateRoamers(&field, &battle);
                        assert(!memcmp(&saved, &save.encounters, sizeof(saved)) && !save.updates);
                        cases++;
                    }
                }
            }
        }
    }
    assert(cases == 180);
    puts("PASS: actual roamer party/update functions, five native slots, static randomization OFF/ON, 180 capture/KO/flee and compatible-state cases");
    puts("PASS: PID/IV/status/level preservation, one-time HP conversion, no drift, colliding replacements and ordinary-wild exclusion; native Roamer remains20 bytes");
    return 0;
}
'''
    directory = ROOT / "build/run-engine-tests"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="roamers-", dir=directory) as temporary:
        work = Path(temporary)
        (work / "nitro").mkdir()
        (work / "nitro/types.h").write_text("#include <stdint.h>\ntypedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;\n", encoding="ascii")
        (work / "generated").mkdir()
        for roster in ["species", "roaming_slots"]:
            names = (ROOT / "generated" / (roster + ".txt")).read_text(encoding="utf-8").splitlines()
            (work / "generated" / (roster + ".h")).write_text("enum {" + ",".join(names) + "};\n", encoding="ascii")
        path, executable = work / "roamers.c", work / "roamers.exe"
        path.write_text(source, encoding="utf-8")
        subprocess.run([compiler, "-std=c99", "-pedantic", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-I", str(work), "-I", str(ROOT / "include"), str(path), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)
    print("NOT TESTED: real native stats/crypto, ARM battles, real saves or emulator gameplay")


if __name__ == "__main__":
    main()
