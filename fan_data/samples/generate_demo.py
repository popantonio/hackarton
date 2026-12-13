"""Write synthetic fan CSVs for the demo: one per festival, with repeat fans and superfans.

Every message is invented from templates. Nothing here comes from real people. Run it again to get
the same files:

    python -m fan_data.samples.generate_demo
"""

import csv
import hashlib
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
SEED = 2026

FESTIVALS = {
    "beach_please": {
        "file": "demo_beach_please.csv",
        "name": "Beach, Please!",
        "place": "Costinești",
        "authors": 320,
        # Only these artists are mentioned, most often first, as a rough guide to how big each name is.
        "artists": ["Travis Scott", "Lil Uzi Vert", "Metro Boomin", "Gunna", "Azteca"],
        "weights": [40, 27, 16, 10, 7],
        "wishes": ["Travis Scott", "Lil Uzi Vert", "Metro Boomin", "Gunna", "Azteca"],
        "ga": ("182€", "1.203 lei"),
        "vip": ("398€", "Ultra VIP"),
        "day": "515 lei",
        "genre": "trap",
        "start": datetime(2026, 5, 20, tzinfo=timezone.utc),
    },
    "galaxia": {
        "file": "demo_galaxia.csv",
        "name": "Galaxia",
        "place": "Nibiru",
        "authors": 280,
        "artists": ["Ozuna", "DJ Snake", "Gordo", "HUGEL", "Nicky Jam", "Salvatore Ganacci"],
        "wishes": ["Bad Bunny", "J Balvin", "Karol G", "Daddy Yankee", "Peggy Gou"],
        "ga": ("659 lei", "659 lei"),
        "vip": ("1.299 lei", "VIP"),
        "day": "449 lei",
        "genre": "reggaeton",
        "start": datetime(2026, 6, 1, tzinfo=timezone.utc),
    },
}

# Persona kinds and how often they appear. Each author keeps one kind, one language and one price mood.
KINDS = {"lineup": 30, "value": 22, "access": 14, "experience": 16, "safety": 6, "vip": 5, "hype": 7}

TEMPLATES = {
    "lineup": {
        "ro": ["{artist} la {place}?? abia astept recitalul ăsta", "Vin doar pentru {artist}, restul line-up-ului e bonus",
               "Cine mai vine pentru {artist}? Setul de anul trecut a fost nebun", "Line-up-ul e ok dar lipsește {wish} ca headliner",
               "{artist} și {artist2} în aceeași seară, nu se poate", "Sper ca {artist} să cânte piesele noi",
               "Dacă aduceți {wish} cumpăr bilet pe loc", "Headliner {artist} e alegerea perfecta pentru {name}",
               "Am ascultat {artist} toată vara, merg sigur", "Artiștii anul ăsta sunt mai slabi, vrem {wish}"],
        "en": ["{artist} at {name} is insane, can't wait for that set", "Only going for {artist}, the rest of the lineup is a bonus",
               "Who else is coming just for {artist}?", "Lineup is fine but we need {wish} as a headliner",
               "{artist} and {artist2} on the same night?? no way", "Please let {artist} play the new songs",
               "Bring {wish} and I'm buying tickets today", "{artist} is the best headliner you've had",
               "Been playing {artist} all summer, I'm there", "Weaker artists this year, give us {wish}"],
    },
    "value": {
        "ro": ["{ga_ro} pe abonament e prea scump pentru un student", "Când e early bird? Anul trecut era mai ieftin",
               "Prețul a crescut iar, nu-mi permit {ga_ro}", "Merită fiecare leu, {ga_ro} pentru {days} zile e ok",
               "Faceți reduceri pentru grupuri, suntem 6 prieteni", "Biletul de o zi la {day} e jaf",
               "Ia-mi banii, nu contează prețul", "Exagerat cu prețurile, plus cazare și mâncare iese o avere",
               "Mai e oferta de early bird activă?", "La {ga_ro} mă gândesc de două ori anul ăsta"],
        "en": ["{ga_en} for the pass is too expensive for students", "When is the early bird? Last year was cheaper",
               "Prices went up again, can't afford {ga_en}", "Worth every euro, {ga_en} for {days} days is fine",
               "Any group discounts? We're 6 friends", "The one-day ticket at {day} is a rip off",
               "Take my money, whatever it costs", "Overpriced once you add camping and food",
               "Is the early bird deal still on?", "At {ga_en} I'm thinking twice this year"],
    },
    "access": {
        "ro": ["Puneți autobuze de la gară la {place}? Anul trecut a fost haos", "Unde e camping-ul și cât costă cortul?",
               "Trenul spre {place} ajunge prea târziu, pun shuttle?", "Parcarea a fost un dezastru, sper să fie mai bine",
               "Cazare în {place} e pe terminate deja", "Există acces pentru scaun cu rotile la scena principală?",
               "Transportul noaptea înapoi la cazare e problema principală", "Cortul meu e gata, abia aștept camping-ul"],
        "en": ["Will there be buses from the station to {place}? Last year was chaos", "Where is the camping and how much is a tent spot?",
               "The train to {place} arrives too late, any shuttle?", "Parking was a disaster, hope it's better",
               "Accommodation in {place} is almost sold out already", "Is the main stage wheelchair accessible?",
               "Night transport back to the hotels is the real problem", "Tent packed, can't wait for camping"],
    },
    "experience": {
        "ro": ["Sunetul la scena principală trebuie să fie mai bun anul ăsta", "Atmosfera de la {name} nu se compară cu nimic",
               "Luminile și artificiile de anul trecut au fost top", "Mai multe toalete și apă gratuită vă rog",
               "Mâncarea a fost scumpă și slabă, sper la mai multe food truck-uri", "Energia mulțimii la {artist} a fost incredibilă",
               "Scena nouă arată superb în teaser", "Băuturile la bar au durat o oră, faceți ceva"],
        "en": ["The sound at the main stage needs to be better this year", "Nothing beats the vibes at {name}",
               "Last year's lights and fireworks were top", "More toilets and free water please",
               "Food was overpriced and bad, more food trucks please", "The crowd energy during {artist} was unreal",
               "The new stage looks amazing in the teaser", "Drinks took an hour at the bar, fix it"],
    },
    "safety": {
        "ro": ["Anul trecut a fost prea aglomerat în față, atenție la siguranță", "Mai multă pază la intrare, a fost înghesuială",
               "Punct medical lângă scenă vă rog", "Mă tem de aglomerație la {artist}, puneți bariere"],
        "en": ["Front of stage was too crowded last year, think about safety", "More security at the gates, it was a crush",
               "Please add a medical point near the stage", "Worried about the crowd during {artist}, add barriers"],
    },
    "vip": {
        "ro": ["Merită {vip_name} la {vip}? Ce include?", "Am luat {vip_name}, sper să fie backstage-ul mai bun",
               "VIP-ul de anul trecut a meritat, iau iar", "Loja VIP lângă scenă ar fi perfectă"],
        "en": ["Is {vip_name} worth {vip}? What's included?", "Got {vip_name}, hope the backstage is better",
               "Last year's VIP was worth it, buying again", "A VIP deck next to the stage would be perfect"],
    },
    "hype": {
        "ro": ["Abia aștept {name}!!!", "Ne vedem la {place} 🔥", "Cea mai bună vară, vin cu toată gașca",
               "Cine mai vine anul ăsta?", "{name} e festivalul anului", "Nu mai pot de nerăbdare"],
        "en": ["Can't wait for {name}!!!", "See you in {place} 🔥", "Best summer ever, bringing the whole crew",
               "Who else is going this year?", "{name} is the festival of the year", "So hyped right now"],
    },
}

CHAT = {
    "ro": ["{artist}!!!", "🔥🔥🔥 {artist}", "cand vine {artist} pe scena?", "sunetul e prea încet", "salut din {place}",
           "prea scump biletul", "merita fiecare ban", "unde e camping-ul?", "vibe-ul e nebun"],
    "en": ["{artist}!!!", "🔥🔥🔥 {artist}", "when is {artist} on?", "sound is too quiet", "hello from {place}",
           "tickets too expensive", "worth every euro", "where is the camping?", "the vibes are insane"],
}


def message(rng, kind, language, fest, favorites):
    lang = language if language != "mixed" else rng.choice(("ro", "en"))
    template = rng.choice(TEMPLATES[kind][lang])
    artist = rng.choice(favorites)
    others = [a for a in fest["artists"] if a not in (artist, "MGL")]
    if "weights" in fest:
        weight = dict(zip(fest["artists"], fest["weights"]))
        artist2 = rng.choices(others, weights=[weight[a] for a in others])[0]
        wish = rng.choices(fest["wishes"], weights=[weight[a] for a in fest["wishes"]])[0]
    else:
        artist2, wish = rng.choice(others), rng.choice(fest["wishes"])
    text = template.format(
        artist=artist, artist2=artist2, wish=wish, place=fest["place"],
        name=fest["name"], ga_ro=fest["ga"][1], ga_en=fest["ga"][0], day=fest["day"], vip=fest["vip"][0],
        vip_name=fest["vip"][1], days=5 if fest is FESTIVALS["beach_please"] else 4)
    if language == "mixed" and rng.random() < 0.5:
        text += rng.choice((" frate", " sincer", " hai că merge", " let's go", " no cap"))
    return text


def _favorites(rng, fest):
    """One or two favourite artists per author, drawn by the festival's weights when it has them."""
    k = rng.choice((1, 1, 2))
    names = [a for a in fest["artists"] if a != "MGL"]
    if "weights" not in fest:
        return rng.sample(names, k=k)
    weights = dict(zip(fest["artists"], fest["weights"]))
    chosen = []
    while len(chosen) < k:
        left = [a for a in names if a not in chosen]
        chosen.append(rng.choices(left, weights=[weights[a] for a in left])[0])
    return chosen


def authors(rng, fest):
    kinds = rng.choices(list(KINDS), weights=list(KINDS.values()), k=fest["authors"])
    for index, kind in enumerate(kinds):
        roll = rng.random()
        count = 1 if roll < 0.55 else rng.randint(2, 4) if roll < 0.85 else rng.randint(5, 9)
        language = rng.choices(("ro", "en", "mixed"), weights=(55, 30, 15))[0]
        favorites = _favorites(rng, fest)
        author_hash = hashlib.sha256(f"synthetic-demo-{fest['file']}-{index}".encode()).hexdigest()
        yield kind, count, language, favorites, author_hash


def rows(fest):
    rng = random.Random(f"{SEED}-{fest['file']}")
    out = []
    for kind, count, language, favorites, author_hash in authors(rng, fest):
        for _ in range(count):
            when = fest["start"] + timedelta(minutes=rng.randint(0, 60 * 24 * 190))
            if rng.random() < 0.15:
                lang = language if language != "mixed" else "ro"
                text = rng.choice(CHAT[lang]).format(artist=rng.choice(favorites), place=fest["place"])
                source = "livestream_chat"
            else:
                # Most messages stay on the author's own topic; some drift so traits are mixed.
                topic = kind if rng.random() < 0.75 else rng.choice(list(KINDS))
                text, source = message(rng, topic, language, fest, favorites), "comment"
            out.append((when, source, text, author_hash))
    out.sort()
    return [{"source_type": s, "text": t, "timestamp": w.isoformat().replace("+00:00", "Z"), "author_hash": a}
            for w, s, t, a in out]


def main():
    for fest in FESTIVALS.values():
        data = rows(fest)
        with open(OUT / fest["file"], "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["source_type", "text", "timestamp", "author_hash"])
            writer.writeheader()
            writer.writerows(data)
        print(f"{fest['file']}: {len(data)} messages from {len({r['author_hash'] for r in data})} authors")


if __name__ == "__main__":
    main()
