#ifndef POKEPLATINUM_RUN_EVENT_ITEMS_H
#define POKEPLATINUM_RUN_EVENT_ITEMS_H

#include <nitro/types.h>

#include "generated/map_headers.h"

// The Regi puzzle variants retain the alternate rooms' original pickups and
// flags. Preserve their existing seeded item keys when entering either map.
static inline u16 RunEventItems_OriginalMap(u16 map)
{
    switch (map) {
    case MAP_HEADER_IRON_RUINS: return MAP_HEADER_IRON_ISLAND_IRON_RUINS;
    case MAP_HEADER_ICEBERG_RUINS: return MAP_HEADER_MT_CORONET_ICEBERG_RUINS;
    case MAP_HEADER_ROCK_PEAK_RUINS: return MAP_HEADER_ROUTE_228_ROCK_PEAK_RUINS;
    default: return map;
    }
}

#endif // POKEPLATINUM_RUN_EVENT_ITEMS_H
