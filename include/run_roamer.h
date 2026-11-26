#ifndef POKEPLATINUM_RUN_ROAMER_H
#define POKEPLATINUM_RUN_ROAMER_H

#include <nitro/types.h>

#include "generated/roaming_slots.h"
#include "generated/species.h"

// Identity belongs to the native event slot, not its randomized species or
// current route. This namespace does not overlap the native map/species keys.
static inline u32 RunRoamer_EventKey(u8 slot)
{
    return 0x524F0000u | slot;
}

static inline u8 RunRoamer_EventSlot(u32 key)
{
    return (key & 0xFFFF0000u) == 0x524F0000u && (key & 0xFFFFu) < ROAMING_SLOT_MAX
        ? key & 0xFFFFu : ROAMING_SLOT_MAX;
}

static inline u16 RunRoamer_OriginalSpecies(u8 slot)
{
    static const u16 species[ROAMING_SLOT_MAX] = {
        [ROAMING_SLOT_MESPRIT] = SPECIES_MESPRIT,
        [ROAMING_SLOT_CRESSELIA] = SPECIES_CRESSELIA,
        [ROAMING_SLOT_DARKRAI] = SPECIES_DARKRAI,
        [ROAMING_SLOT_MOLTRES] = SPECIES_MOLTRES,
        [ROAMING_SLOT_ZAPDOS] = SPECIES_ZAPDOS,
        [ROAMING_SLOT_ARTICUNO] = SPECIES_ARTICUNO,
    };
    return slot < ROAMING_SLOT_MAX ? species[slot] : SPECIES_NONE;
}

#endif // POKEPLATINUM_RUN_ROAMER_H
