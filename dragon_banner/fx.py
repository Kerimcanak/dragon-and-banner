# Cosmetic-only RNG, weather definitions, seasonal flavor, and map rumor ticker text
import random

# Separate cosmetic RNG so gameplay random.* sequence is never disturbed
FX_RNG = random.Random()

WEATHER_TYPES = ("clear", "rain", "snow", "fog", "wind", "petals", "leaves")

WEATHER_LABELS = {
    "clear": "Clear skies across the realm",
    "rain": "Rains sweep across the riverlands",
    "snow": "Early snow dusts the northern passes",
    "fog": "Morning fog shrouds the valleys",
    "wind": "Steppe winds howl down from the north",
    "petals": "Cherry blossoms drift on the breeze",
    "leaves": "Crisp autumn leaves scatter across the roads",
}

SEASON_FLAVOR = {
    0: [
        "Plum blossoms open in the Forbidden City",
        "Spring thaw swells the Yellow River",
        "Wild geese return north over Shanhai Pass",
        "Farmers mend dikes along the Yangtze",
        "Lanterns sway along Mukden's avenues",
        "New green shoots cover the Liaodong plains",
        "Merchant junks weigh anchor in the Bohai Sea",
        "Clear morning drums echo across the garrison",
    ],
    1: [
        "Geese fly south over the Great Wall",
        "Harvest smoke rises from the valley villages",
        "Cold gusts rattle the banners at Ningyuan",
        "Golden reeds bend along the Grand Canal",
        "Autumn frost silvers the Chahar grasslands",
        "Watchfires burn bright along the mountain passes",
        "Granaries fill across the river provinces",
        "Crisp twilight settles over the Middle Kingdom",
    ],
}

RUMORS = [
    "Merchants whisper of silk prices rising in Hangzhou",
    "A bright comet was spotted at dusk over Mukden",
    "Monks of Mount Wutai pray for peace across the realm",
    "Salt smugglers dodge river patrols near Jinan",
    "Storytellers in Nanjing recite tales of ancient heroes",
    "Master smiths in Taiyuan cast new bronze temple bells",
    "Wild horses thunder across the Chahar steppe at dawn",
    "Fishermen report calm tides along the Bohai coast",
    "Tea caravans wind slowly through the Chengdu gorges",
    "Calligraphers gather at the Beijing Imperial Academy",
    "Watchmen at Shanhai Pass hear distant horns in the mist",
    "Lantern makers prepare festival silks in Kaifeng",
    "Nomad scouts trade pelts for ironware at the frontier",
    "Grain barges crowd the docks along the Yangtze River",
    "Herbalists climb the misty slopes south of Wuchang",
    "Travelling actors perform opera in the markets of Xi'an",
    "Falconers ride out from Jinzhou under pale skies",
    "Carpenters repair the wooden bridges outside Nanjing",
    "Old veterans swap stories around campfires at Datong",
    "Snowmelt feeds the streams beyond the northern pass",
    "Jade carvers unveil a dragon seal in the capital",
    "Banners snap sharply in the afternoon steppe gale",
    "Porcelain kilns burn through the night south of the river",
    "Night watchmen strike bronze gongs at the third hour",
    "Wild cranes circle above the misty reed marshes",
    "Courier riders change mounts at the post road stations",
    "Temple incense drifts across the courtyards of Beijing",
    "Steppe riders sing throat-songs beside glowing embers",
    "Musketeers drill at dawn along the Ningyuan ramparts",
    "Rain-swollen ferries cross between Wuchang and Hankou",
]


def roll_weather(season_idx: int) -> str:
    if season_idx == 0:
        choices = ("petals", "clear", "rain", "fog", "wind")
        weights = (30, 30, 25, 10, 5)
    else:
        choices = ("leaves", "clear", "wind", "rain", "snow", "fog")
        weights = (30, 25, 15, 15, 10, 5)
    return FX_RNG.choices(choices, weights=weights, k=1)[0]
