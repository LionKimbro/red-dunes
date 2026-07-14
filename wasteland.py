#!/usr/bin/env python3
"""
Red Dunes: an ASCII sandbox survival adventure.

Run with:
    python wasteland.py
"""

from __future__ import annotations

import json
import os
import random
import shutil
import sys
import textwrap
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable


SAVE_FILE = Path("red_dunes_save.json")
WORLD_W = 41
WORLD_H = 25
VISION_START = 1


TERRAINS = {
    ".": ("hardpan", "Cracked salt-hard earth, pale as old bone.", 1),
    ":": ("dunes", "Wind-combed red dunes. Every step steals water.", 2),
    "^": ("ridge", "Knife-backed ridges and broken stone.", 3),
    "~": ("dry wash", "A dry riverbed twisting between chalk banks.", 1),
    "#": ("ruins", "Concrete ribs and sunken asphalt.", 2),
    "=": ("road", "A dead highway aimed at the horizon.", 1),
}


LOCATION_TYPES = {
    "A": "Ash Gate",
    "O": "Oasis of Needles",
    "T": "Tin Psalm",
    "M": "Graveglass Mine",
    "C": "The Barbecue Court",
    "R": "Halcyon Relay",
    "P": "Solar Cathedral",
    "K": "Kinder Camp",
    "V": "Vault Mirrorgreen",
    "N": "Northstar Silo",
    "G": "Glass Library",
    "D": "Drone Grave",
    "B": "Buried Station",
}


HELP = """
Core commands:
  map, look, stats, inventory, quest, crew, help
  n/s/e/w or travel north/south/east/west
  scavenge, camp, rest, eat, drink, hunt, dig
  craft, build, recruit, talk, enter, use <thing>
  attack, flee, save, load, quit

Map legend:
  @ you    . hardpan   : dunes    ^ ridge    ~ wash
  # ruins  = road      uppercase letters are major sites

Survival:
  Thirst and hunger rise with travel. Water filters, solar stills,
  farms, storage, crew, and underground rooms make longer expeditions viable.
"""


RECIPES = {
    "shiv": {"scrap": 3},
    "pipe rifle": {"scrap": 12, "parts": 4},
    "bullets": {"scrap": 2, "powder": 1},
    "water filter": {"scrap": 6, "cloth": 2, "charcoal": 1},
    "medkit": {"cloth": 3, "chem": 1},
    "solar still": {"scrap": 8, "glass": 2, "cloth": 2},
    "rad cloak": {"cloth": 6, "chem": 2},
    "signal mast": {"scrap": 16, "parts": 6, "glass": 2},
}


BASE_ROOMS = {
    "dugout": {"scrap": 8},
    "cistern": {"scrap": 12, "parts": 2},
    "workbench": {"scrap": 10, "parts": 3},
    "infirmary": {"scrap": 12, "cloth": 4, "chem": 2},
    "mushroom beds": {"scrap": 10, "cloth": 5, "charcoal": 3},
    "armory": {"scrap": 18, "parts": 5},
    "radio room": {"scrap": 20, "parts": 8, "glass": 2},
}


QUEST_ORDER = [
    "Reach Tin Psalm and speak to Marshal Inez.",
    "Rescue the Kinder Camp from the raiders.",
    "Recover the pump key from Graveglass Mine.",
    "Bring the Halcyon Relay online.",
    "Steal a power core from the Drone Grave or Solar Cathedral.",
    "Open Vault Mirrorgreen.",
    "Defend the Verdant Pump and choose who drinks first.",
]


ENEMIES = [
    {
        "name": "sun-mad drifter",
        "hp": 12,
        "attack": 4,
        "loot": {"scrap": (1, 5), "food": (0, 1)},
        "speech": "I buried my shadow. Yours looks fresh.",
    },
    {
        "name": "cannibal scout",
        "hp": 16,
        "attack": 5,
        "loot": {"scrap": (2, 6), "bullets": (0, 2), "food": (0, 1)},
        "speech": "Meat walks. Meat talks.",
    },
    {
        "name": "glassback mutant",
        "hp": 22,
        "attack": 7,
        "loot": {"chem": (0, 2), "charcoal": (1, 3)},
        "speech": "Its crystal spines hum with stolen radio voices.",
    },
    {
        "name": "audit robot",
        "hp": 28,
        "attack": 8,
        "loot": {"parts": (2, 6), "scrap": (3, 8)},
        "speech": "CITIZEN: YOUR SURVIVAL PERMIT HAS EXPIRED.",
    },
]


SITE_ENEMIES = {
    "C": {"name": "Butcher-Saint", "hp": 48, "attack": 10, "loot": {"bullets": (8, 18), "food": (4, 9)}},
    "M": {"name": "mother mutant", "hp": 42, "attack": 9, "loot": {"chem": (3, 7), "glass": (3, 6)}},
    "D": {"name": "war drone nest", "hp": 55, "attack": 12, "loot": {"parts": (6, 12), "power core": (1, 1)}},
    "P": {"name": "mirror priest in battle armor", "hp": 50, "attack": 11, "loot": {"glass": (4, 8), "power core": (1, 1)}},
    "V": {"name": "vault defense angel", "hp": 65, "attack": 13, "loot": {"bullets": (12, 24)}},
}


@dataclass
class Crew:
    name: str
    role: str
    hp: int
    max_hp: int
    attack: int
    perk: str
    loyalty: int = 50


@dataclass
class Base:
    name: str
    x: int
    y: int
    rooms: list[str] = field(default_factory=lambda: ["camp"])
    water: int = 0
    food: int = 0


@dataclass
class GameState:
    x: int = WORLD_W // 2
    y: int = WORLD_H // 2
    day: int = 1
    hour: int = 7
    hp: int = 36
    max_hp: int = 36
    stamina: int = 28
    max_stamina: int = 28
    hunger: int = 18
    thirst: int = 24
    morale: int = 52
    radiation: int = 0
    scrap: int = 14
    parts: int = 2
    cloth: int = 2
    chem: int = 0
    glass: int = 0
    powder: int = 1
    charcoal: int = 0
    water: int = 6
    food: int = 4
    bullets: int = 6
    items: list[str] = field(default_factory=lambda: ["rusty revolver", "canteen", "bedroll"])
    crew: list[Crew] = field(default_factory=list)
    bases: list[Base] = field(default_factory=list)
    discovered: list[list[bool]] = field(default_factory=list)
    visited_sites: list[str] = field(default_factory=list)
    flags: dict[str, bool] = field(default_factory=dict)
    quest_step: int = 0
    alive: bool = True
    won: bool = False
    current_enemy: dict | None = None
    in_site: str | None = None
    fast_text: bool = False


class RedDunes:
    def __init__(self) -> None:
        self.rng = random.Random()
        self.world = self.generate_world()
        self.locations = self.place_locations()
        self.state = GameState()
        self.state.discovered = [[False for _ in range(WORLD_W)] for _ in range(WORLD_H)]
        self.reveal()

    def generate_world(self) -> list[list[str]]:
        world = [["." for _ in range(WORLD_W)] for _ in range(WORLD_H)]
        for y in range(WORLD_H):
            for x in range(WORLD_W):
                roll = (x * 37 + y * 19 + x * y * 3) % 101
                if x == WORLD_W // 2 or y == WORLD_H // 2:
                    ch = "="
                elif roll < 13:
                    ch = ":"
                elif roll < 24:
                    ch = "^"
                elif roll < 33:
                    ch = "~"
                elif roll < 41:
                    ch = "#"
                else:
                    ch = "."
                world[y][x] = ch
        return world

    def place_locations(self) -> dict[tuple[int, int], str]:
        return {
            (WORLD_W // 2, WORLD_H // 2): "A",
            (23, 12): "T",
            (31, 4): "O",
            (30, 19): "M",
            (12, 18): "C",
            (8, 8): "R",
            (35, 13): "P",
            (16, 6): "K",
            (6, 20): "V",
            (35, 22): "N",
            (4, 3): "G",
            (26, 3): "D",
            (20, 20): "B",
        }

    def run(self) -> None:
        self.clear()
        self.title()
        self.scene(
            "LEFT",
            "Old Jessa",
            "You wake under a billboard that still promises rain. "
            "Your canteen is half-full. The horizon is on fire. "
            "Somewhere west, Vault Mirrorgreen is real, and its Verdant Pump could make "
            "one valley green again.",
        )
        self.print_wrapped("Type 'help' for commands. Type 'map' to see what the wastes will admit.")
        while self.state.alive and not self.state.won:
            self.reveal()
            prompt = f"\n[D{self.state.day} {self.state.hour:02d}:00 | HP {self.state.hp}/{self.state.max_hp} | W {self.state.water} F {self.state.food} B {self.state.bullets}]> "
            try:
                command = input(prompt).strip()
            except (EOFError, KeyboardInterrupt):
                print("\nThe desert keeps your place.")
                return
            if not command:
                continue
            self.handle(command.lower())

    def title(self) -> None:
        print(
            r"""
 ____          _   ____                      
|  _ \ ___  __| | |  _ \ _   _ _ __   ___  ___
| |_) / _ \/ _` | | | | | | | | '_ \ / _ \/ __|
|  _ <  __/ (_| | | |_| | |_| | | | |  __/\__ \
|_| \_\___|\__,_| |____/ \__,_|_| |_|\___||___/

     A desert post-apocalyptic ASCII survival adventure
"""
        )

    def handle(self, command: str) -> None:
        verb, *rest = command.split()
        arg = " ".join(rest)
        aliases = {
            "north": "n",
            "south": "s",
            "east": "e",
            "west": "w",
            "i": "inventory",
            "inv": "inventory",
            "status": "stats",
            "q": "quest",
            "l": "look",
        }
        verb = aliases.get(verb, verb)
        if verb in ("n", "s", "e", "w"):
            self.travel(verb)
        elif verb == "travel":
            self.travel({"north": "n", "south": "s", "east": "e", "west": "w"}.get(arg, arg[:1]))
        elif verb == "map":
            self.show_map()
        elif verb == "look":
            self.look()
        elif verb == "stats":
            self.stats()
        elif verb == "inventory":
            self.inventory()
        elif verb == "quest":
            self.quest()
        elif verb == "crew":
            self.show_crew()
        elif verb == "help":
            print(HELP)
        elif verb == "scavenge":
            self.scavenge()
        elif verb == "hunt":
            self.hunt()
        elif verb in ("camp", "rest"):
            self.rest()
        elif verb == "eat":
            self.eat()
        elif verb == "drink":
            self.drink()
        elif verb == "craft":
            self.craft(arg)
        elif verb == "build":
            self.build(arg)
        elif verb == "dig":
            self.dig()
        elif verb == "talk":
            self.talk()
        elif verb == "recruit":
            self.recruit()
        elif verb == "enter":
            self.enter_site()
        elif verb == "use":
            self.use(arg)
        elif verb == "attack":
            self.attack()
        elif verb == "flee":
            self.flee()
        elif verb == "save":
            self.save()
        elif verb == "load":
            self.load()
        elif verb == "fast":
            self.state.fast_text = not self.state.fast_text
            print(f"Text pacing {'fast' if self.state.fast_text else 'dramatic'}.")
        elif verb in ("quit", "exit"):
            self.state.alive = False
            print("You fold the map and leave the dunes for now.")
        else:
            print("The desert does not understand. Try 'help'.")

    def show_map(self) -> None:
        s = self.state
        self.reveal()
        print()
        for y in range(WORLD_H):
            row = []
            for x in range(WORLD_W):
                if x == s.x and y == s.y:
                    row.append("@")
                elif not s.discovered[y][x]:
                    row.append(" ")
                elif (x, y) in self.locations:
                    row.append(self.locations[(x, y)])
                else:
                    row.append(self.world[y][x])
            print("".join(row))
        print("Legend: @ you | uppercase = sites | fog hides everything beyond your known ground.")

    def look(self) -> None:
        terrain = self.tile()
        name, desc, cost = TERRAINS[terrain]
        site = self.site_here()
        print(f"\nYou stand on {name}. {desc}")
        if site:
            print(f"Here: {LOCATION_TYPES[site]} [{site}]. Type 'enter' or 'talk'.")
        base = self.base_here()
        if base:
            print(f"Base: {base.name}. Rooms: {', '.join(base.rooms)}. Stores: {base.water} water, {base.food} food.")
        if self.state.current_enemy:
            e = self.state.current_enemy
            print(f"Threat: {e['name']} ({e['hp']} HP). Type 'attack' or 'flee'.")

    def stats(self) -> None:
        s = self.state
        print(
            f"""
HP:       {s.hp}/{s.max_hp}
Stamina:  {s.stamina}/{s.max_stamina}
Hunger:   {s.hunger}/100
Thirst:   {s.thirst}/100
Morale:   {s.morale}/100
Rads:     {s.radiation}/100
Time:     Day {s.day}, {s.hour:02d}:00
Position: {s.x},{s.y}
"""
        )

    def inventory(self) -> None:
        s = self.state
        resources = {
            "water": s.water,
            "food": s.food,
            "bullets": s.bullets,
            "scrap": s.scrap,
            "parts": s.parts,
            "cloth": s.cloth,
            "chem": s.chem,
            "glass": s.glass,
            "powder": s.powder,
            "charcoal": s.charcoal,
        }
        print("Resources: " + ", ".join(f"{k}={v}" for k, v in resources.items()))
        print("Items: " + (", ".join(s.items) if s.items else "nothing but bad decisions"))
        print("\nCraftable:")
        for name, req in RECIPES.items():
            print(f"  {name}: " + ", ".join(f"{k} {v}" for k, v in req.items()))

    def quest(self) -> None:
        print("\nStoryline: The Verdant Pump")
        for i, line in enumerate(QUEST_ORDER):
            mark = "DONE" if i < self.state.quest_step else "NOW " if i == self.state.quest_step else "...."
            print(f"  [{mark}] {line}")
        print("\nSandbox truth: you can ignore destiny, build a bunker, and become a rumor with a water filter.")

    def show_crew(self) -> None:
        if not self.state.crew:
            print("You travel alone. That is clean, quiet, and dangerous.")
            return
        for c in self.state.crew:
            print(f"{c.name}, {c.role}: HP {c.hp}/{c.max_hp}, attack {c.attack}, loyalty {c.loyalty}. Perk: {c.perk}")

    def travel(self, direction: str) -> None:
        if self.state.current_enemy:
            print("Something is in your face. Deal with it or flee.")
            return
        dx, dy = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}.get(direction, (0, 0))
        nx, ny = self.state.x + dx, self.state.y + dy
        if not (0 <= nx < WORLD_W and 0 <= ny < WORLD_H):
            print("Beyond that lies heat shimmer and certain death.")
            return
        self.state.x, self.state.y = nx, ny
        cost = TERRAINS[self.tile()][2]
        self.state.stamina -= cost
        self.state.thirst += 3 + (1 if self.tile() == ":" else 0)
        self.state.hunger += 2
        self.advance_time(1)
        self.reveal()
        print(f"You move {direction}.")
        self.random_event()
        self.check_survival()

    def scavenge(self) -> None:
        if self.state.current_enemy:
            print("No time to pick through rubble while trouble breathes on you.")
            return
        terrain = self.tile()
        self.advance_time(2)
        self.state.stamina -= 4
        self.state.thirst += 5
        self.state.hunger += 4
        table = {
            "#": [("scrap", 2, 8), ("parts", 0, 3), ("cloth", 0, 3), ("chem", 0, 1), ("bullets", 0, 3)],
            "^": [("scrap", 0, 3), ("glass", 0, 2), ("powder", 0, 2)],
            "~": [("water", 0, 2), ("cloth", 0, 2), ("charcoal", 1, 3)],
            ":": [("glass", 0, 2), ("scrap", 0, 2)],
            ".": [("scrap", 0, 4), ("food", 0, 1), ("cloth", 0, 2)],
            "=": [("scrap", 1, 5), ("parts", 0, 2), ("bullets", 0, 2)],
        }
        found = []
        for resource, lo, hi in table[terrain]:
            amount = random.randint(lo, hi)
            if amount:
                self.add_resource(resource, amount)
                found.append(f"{amount} {resource}")
        if "workbench" in self.base_rooms_here():
            self.add_resource("parts", 1)
            found.append("1 parts from your sorted bins")
        print("You scavenge: " + (", ".join(found) if found else "only dust and a dead radio song."))
        if random.random() < 0.18:
            self.spawn_enemy()
        self.check_survival()

    def hunt(self) -> None:
        self.advance_time(3)
        self.state.stamina -= 6
        self.state.thirst += 6
        if self.state.bullets > 0 and random.random() < 0.65:
            self.state.bullets -= 1
            food = random.randint(2, 5)
            self.state.food += food
            print(f"You spend one bullet and bring back {food} food.")
        elif random.random() < 0.25:
            self.state.food += 1
            print("You trap a pale lizard with a bootlace. It tastes like fear and salt.")
        else:
            print("Tracks vanish in the wind. You return hungrier.")
            self.state.hunger += 8
        self.check_survival()

    def rest(self) -> None:
        hours = 6 if self.base_here() else 4
        self.advance_time(hours)
        self.state.stamina = min(self.state.max_stamina, self.state.stamina + hours * 4)
        heal = 7 if "infirmary" in self.base_rooms_here() else 3
        self.state.hp = min(self.state.max_hp, self.state.hp + heal)
        self.state.hunger += hours
        self.state.thirst += hours + (0 if "dugout" in self.base_rooms_here() else 2)
        self.produce_base_supplies()
        print(f"You rest for {hours} hours. The wind writes and erases your name.")
        self.check_survival()

    def eat(self) -> None:
        if self.state.food <= 0:
            print("No food.")
            return
        self.state.food -= 1
        self.state.hunger = max(0, self.state.hunger - 24)
        self.state.morale = min(100, self.state.morale + 2)
        print("You eat carefully. Crumbs are a form of accounting.")

    def drink(self) -> None:
        if self.state.water <= 0:
            print("No water.")
            return
        self.state.water -= 1
        self.state.thirst = max(0, self.state.thirst - 30)
        print("You drink. For three seconds, the world is kind.")

    def craft(self, arg: str) -> None:
        if not arg:
            self.inventory()
            return
        if arg not in RECIPES:
            print("Unknown recipe. Type 'inventory' to list recipes.")
            return
        req = RECIPES[arg]
        if not self.can_pay(req):
            print("You lack: " + self.missing(req))
            return
        self.pay(req)
        if arg == "bullets":
            made = 6 if "armory" in self.base_rooms_here() else 4
            self.state.bullets += made
            print(f"You press and pack {made} bullets.")
            return
        if arg in ("water filter", "solar still", "signal mast") and arg in self.state.items:
            print("You already have one; you patch the spare into your base stores.")
            self.state.scrap += 2
            return
        self.state.items.append(arg)
        print(f"You craft {arg}.")
        if arg == "water filter":
            self.scene("RIGHT", "Your Hands", "Sand. Charcoal. Cloth. Patience. The first clean drops look impossible.")
        if arg == "signal mast":
            self.state.quest_step = max(self.state.quest_step, 4)
            self.scene("LEFT", "Halcyon Relay", "Signal reacquired. Vault Mirrorgreen accepts pilgrims, thieves, and fools.")

    def build(self, arg: str) -> None:
        base = self.base_here()
        if not base:
            print("You need a base here first. Try 'dig' to start one.")
            return
        if not arg:
            print("Buildable rooms:")
            for name, req in BASE_ROOMS.items():
                print(f"  {name}: " + ", ".join(f"{k} {v}" for k, v in req.items()))
            return
        if arg not in BASE_ROOMS:
            print("Unknown room.")
            return
        if arg in base.rooms:
            print("Already built.")
            return
        req = BASE_ROOMS[arg]
        if not self.can_pay(req):
            print("You lack: " + self.missing(req))
            return
        self.pay(req)
        base.rooms.append(arg)
        self.advance_time(5)
        print(f"You build {arg} at {base.name}.")
        if arg == "radio room":
            self.state.morale += 8
            self.scene("RIGHT", "Radio", "Voices answer. Not all kind. Enough human.")

    def dig(self) -> None:
        base = self.base_here()
        if base:
            if "dugout" in base.rooms:
                print("You deepen the tunnels, cool and quiet below the murder sun.")
                self.advance_time(3)
                self.state.stamina -= 5
                if random.random() < 0.3:
                    self.add_resource("scrap", random.randint(2, 5))
                    print("Your shovel bites into an old maintenance locker.")
            else:
                print("You need to build a dugout room to make this place properly underground.")
            return
        if self.state.scrap < 6:
            print("You need 6 scrap to brace a starting shelter.")
            return
        self.state.scrap -= 6
        name = f"Base {len(self.state.bases) + 1}"
        self.state.bases.append(Base(name=name, x=self.state.x, y=self.state.y, rooms=["camp", "dugout"]))
        self.advance_time(6)
        self.scene("LEFT", name, "A hatch under rusted sheet metal. A room under the hatch. A breath under the world.")
        print(f"You establish {name}.")

    def talk(self) -> None:
        site = self.site_here()
        if not site:
            if self.state.crew:
                c = random.choice(self.state.crew)
                self.scene("LEFT", c.name, self.crew_line(c))
            else:
                print("You talk to the wind. It has notes.")
            return
        self.site_talk(site)

    def recruit(self) -> None:
        site = self.site_here()
        recruits = {
            "T": Crew("Sable", "scout", 22, 22, 4, "vision +1 after joining", 60),
            "K": Crew("Mako", "mechanic", 24, 24, 5, "extra parts from scavenge", 55),
            "O": Crew("Sister Vale", "medic", 20, 20, 3, "better rest healing", 65),
            "G": Crew("Archivist Noon", "lorekeeper", 18, 18, 2, "quest hints and morale", 70),
        }
        if site not in recruits:
            print("No one here is ready to ride with you.")
            return
        recruit = recruits[site]
        if any(c.name == recruit.name for c in self.state.crew):
            print(f"{recruit.name} is already with you.")
            return
        if site == "K" and not self.state.flags.get("kinder_saved"):
            print("Mako will not leave until Kinder Camp is safe.")
            return
        self.state.crew.append(recruit)
        self.scene("RIGHT", recruit.name, f"I'll ride. But I vote we do not die for nothing.")
        if recruit.name == "Sable":
            self.reveal(radius=2)

    def enter_site(self) -> None:
        site = self.site_here()
        if not site:
            print("There is nowhere special to enter here.")
            return
        self.state.in_site = site
        handlers: dict[str, Callable[[], None]] = {
            "A": self.site_ash_gate,
            "T": self.site_tin_psalm,
            "K": self.site_kinder,
            "M": self.site_mine,
            "R": self.site_relay,
            "D": self.site_drone_grave,
            "P": self.site_solar,
            "V": self.site_vault,
            "O": self.site_oasis,
            "C": self.site_cannibal,
            "G": self.site_library,
            "N": self.site_silo,
            "B": self.site_station,
        }
        handlers[site]()
        if site not in self.state.visited_sites:
            self.state.visited_sites.append(site)

    def use(self, arg: str) -> None:
        if not arg:
            print("Use what?")
            return
        site = self.site_here()
        if arg == "water filter" and "water filter" in self.state.items:
            gained = 3 if site == "O" or self.tile() == "~" else 1
            self.state.water += gained
            self.advance_time(1)
            print(f"You filter enough sludge, dew, or hope for {gained} water.")
            return
        if arg == "medkit" and "medkit" in self.state.items:
            self.state.items.remove("medkit")
            self.state.hp = min(self.state.max_hp, self.state.hp + 18)
            print("You use a medkit. Pain becomes information instead of weather.")
            return
        if arg == "signal mast" and "signal mast" in self.state.items:
            self.state.quest_step = max(self.state.quest_step, 4)
            print("The mast points you toward Vault Mirrorgreen in the southwest.")
            return
        if arg in ("pump key", "power core") and site == "V":
            self.site_vault()
            return
        print("Nothing useful happens.")

    def attack(self) -> None:
        enemy = self.state.current_enemy
        if not enemy:
            print("You shadowbox. The shadow wins on style.")
            return
        weapon = self.weapon_damage()
        if self.state.bullets > 0 and ("revolver" in " ".join(self.state.items) or "pipe rifle" in self.state.items):
            self.state.bullets -= 1
            player_damage = random.randint(weapon, weapon + 8)
            print(f"You fire. {player_damage} damage.")
        else:
            player_damage = random.randint(2, weapon)
            print(f"You strike. {player_damage} damage.")
        enemy["hp"] -= player_damage + sum(c.attack for c in self.state.crew if c.hp > 0)
        if enemy["hp"] <= 0:
            print(f"{enemy['name']} falls.")
            for res, (lo, hi) in enemy.get("loot", {}).items():
                amount = random.randint(lo, hi)
                if amount:
                    self.add_resource(res, amount)
                    print(f"  Loot: {amount} {res}")
            self.after_enemy(enemy)
            self.state.current_enemy = None
            return
        damage = max(1, random.randint(1, enemy["attack"]) - len(self.state.crew))
        self.take_damage(damage)
        print(f"{enemy['name']} hits you for {damage}.")
        for c in self.state.crew:
            if c.hp > 0 and random.random() < 0.18:
                c.hp = max(0, c.hp - random.randint(1, 5))
                print(f"{c.name} is hurt.")
        self.check_survival()

    def flee(self) -> None:
        if not self.state.current_enemy:
            print("You flee with dignity from an empty patch of dirt.")
            return
        if random.random() < 0.7:
            print("You break contact and run.")
            self.state.current_enemy = None
            self.state.stamina -= 6
            self.advance_time(1)
        else:
            damage = random.randint(2, self.state.current_enemy["attack"])
            self.take_damage(damage)
            print(f"You fail to shake it and take {damage} damage.")
            self.check_survival()

    def site_talk(self, site: str) -> None:
        if site == "T":
            self.scene("LEFT", "Marshal Inez", "Tin Psalm has walls, wells, and too few hands. Find the Verdant Pump and we stop choosing which children drink.")
            self.state.quest_step = max(self.state.quest_step, 1)
        elif site == "K":
            self.scene("RIGHT", "Mako", "Cannibals circle at dusk. Help us, and my wrench is yours.")
        elif site == "O":
            self.scene("LEFT", "Sister Vale", "Water can be holy or poisoned. The difference is patience.")
        elif site == "G":
            self.scene("RIGHT", "Archivist Noon", "Mirrorgreen needs a key, a living signal, and a sun-heart. Poems are rarely this literal.")
        elif site == "C":
            self.scene("LEFT", "The Court", "The dinner bell is made of femurs. It rings by itself.")
        elif site == "V":
            self.scene("RIGHT", "Vault Door", "PUMP KEY? SIGNAL? CORE? DECLARE INTENT.")
        else:
            print("There are marks, bones, or machines here, but no easy conversation.")

    def site_ash_gate(self) -> None:
        print(
            """
Ash Gate is not a town so much as a mistake that learned carpentry.
Your old camp squats under freeway shade. A buried culvert could become a base.
"""
        )
        if not self.base_here():
            print("Try 'dig' here to turn the culvert into a defensible underground shelter.")

    def site_tin_psalm(self) -> None:
        print(
            """
Tin Psalm rises behind bus-wall ramparts. Bells made from oxygen tanks ring for patrols,
births, and attacks. Traders watch your hands; children watch your canteen.
"""
        )
        if self.state.quest_step < 1:
            self.site_talk("T")
        if self.state.scrap >= 5:
            print("A trader swaps you 2 water and 2 food for 5 scrap.")
            self.state.scrap -= 5
            self.state.water += 2
            self.state.food += 2

    def site_kinder(self) -> None:
        if self.state.flags.get("kinder_saved"):
            print("Kinder Camp is patched and noisy with stubborn life. Mako can be recruited here.")
            return
        self.scene("LEFT", "Raid Horn", "The camp freezes. On the ridge: masks, cleavers, engines without mufflers.")
        self.state.current_enemy = {"name": "raider pack", "hp": 34, "attack": 8, "loot": {"scrap": (4, 8), "bullets": (2, 6)}}
        print("Defeat the raider pack with 'attack'.")
        self.state.quest_step = max(self.state.quest_step, 1)
        self.state.flags["kinder_battle_started"] = True

    def site_mine(self) -> None:
        if "pump key" in self.state.items:
            print("Graveglass Mine is quiet now, its glittering tunnels exhausted of prophecy.")
            return
        print("Graveglass Mine descends through black quartz and emergency signs in three dead languages.")
        self.state.current_enemy = dict(SITE_ENEMIES["M"])
        self.state.current_enemy["after"] = "pump_key"
        print("A mother mutant unfolds from the crystal. Defeat it to claim the pump key.")

    def site_relay(self) -> None:
        print("Halcyon Relay spears the sky. Its dish points at a satellite that refuses to admit it is dead.")
        if "signal mast" in self.state.items or self.can_pay(RECIPES["signal mast"]):
            if "signal mast" not in self.state.items:
                self.craft("signal mast")
            self.state.flags["relay_online"] = True
            self.state.quest_step = max(self.state.quest_step, 4)
            self.scene("RIGHT", "Halcyon", "Handshake accepted. Mirrorgreen hears you.")
        else:
            print("You need a signal mast: scrap 16, parts 6, glass 2.")

    def site_drone_grave(self) -> None:
        if "power core" in self.state.items:
            print("Dead drones glitter like beetle shells. You already took the brightest heart.")
            return
        print("The Drone Grave twitches under dunes. Not all machines here are dead.")
        self.state.current_enemy = dict(SITE_ENEMIES["D"])
        self.state.current_enemy["after"] = "power_core"

    def site_solar(self) -> None:
        if "power core" in self.state.items:
            print("Solar Cathedral still burns white in the distance. You owe it nothing.")
            return
        print("Mirrors taller than houses kneel around a tower of light.")
        self.state.current_enemy = dict(SITE_ENEMIES["P"])
        self.state.current_enemy["after"] = "power_core"

    def site_vault(self) -> None:
        needs = []
        if "pump key" not in self.state.items:
            needs.append("pump key")
        if "power core" not in self.state.items:
            needs.append("power core")
        if not self.state.flags.get("relay_online") and "signal mast" not in self.state.items:
            needs.append("online relay or signal mast")
        if needs:
            print("Vault Mirrorgreen refuses you. Needed: " + ", ".join(needs) + ".")
            return
        if not self.state.flags.get("vault_guard_defeated"):
            self.scene("LEFT", "Vault Mirrorgreen", "WELCOME BACK, SPECIES. PLEASE SURVIVE AUTHENTICATION.")
            self.state.current_enemy = dict(SITE_ENEMIES["V"])
            self.state.current_enemy["after"] = "vault_guard"
            return
        self.scene("RIGHT", "Verdant Pump", "Water climbs from the dark in a glass throat. The first green smell breaks everyone who remembers trees.")
        self.scene("LEFT", "Marshal Inez", "Tin Psalm drinks first, then the road camps. Keep a share for wanderers. Make this a beginning, not a throne.")
        self.state.quest_step = len(QUEST_ORDER)
        self.state.won = True
        print("\nYou win the storyline. The sandbox remains in every direction your imagination can stand.")

    def site_oasis(self) -> None:
        print("The Oasis of Needles is ringed by cactus and old syringe trees.")
        if "water filter" in self.state.items:
            self.state.water += 6
            self.state.radiation = max(0, self.state.radiation - 5)
            print("Your filter makes the oasis safe enough. +6 water, radiation eased.")
        else:
            self.state.water += 3
            self.state.radiation += 8
            print("You take water, but it shines faintly blue. +3 water, +8 rads.")

    def site_cannibal(self) -> None:
        if self.state.flags.get("court_broken"):
            print("The Barbecue Court is ash and flies.")
            return
        self.scene("RIGHT", "Butcher-Saint", "Every law is hunger wearing a hat.")
        self.state.current_enemy = dict(SITE_ENEMIES["C"])
        self.state.current_enemy["after"] = "court_broken"

    def site_library(self) -> None:
        print("The Glass Library stores maps between panes of fused sand.")
        self.reveal(radius=3)
        self.state.morale += 3
        print("Your map opens like an eye. Vision temporarily expands around you.")

    def site_silo(self) -> None:
        print("Northstar Silo is sealed by a keypad, a skeleton, and a warning about democracy.")
        if "Archivist Noon" in [c.name for c in self.state.crew]:
            self.state.bullets += 20
            self.state.powder += 4
            print("Noon finds the launch officer's birthday in a personnel hymn. The armory opens.")
        else:
            print("Someone who loves old records might crack this place.")

    def site_station(self) -> None:
        print("A buried rail station waits below the sand, tiled in blue and full of cool echoes.")
        if self.state.scrap >= 10 and not self.base_here():
            print("This would make a strong underground base. Try 'dig'.")
        self.state.cloth += 2
        self.state.scrap += 3
        print("You salvage tarps and bench brackets.")

    def random_event(self) -> None:
        roll = random.random()
        if roll < 0.08:
            self.spawn_enemy()
        elif roll < 0.13:
            water = random.randint(1, 3)
            self.state.water += water
            print(f"You find a cracked emergency bottle under a road sign. +{water} water.")
        elif roll < 0.17:
            self.scene("LEFT", "Stranger", "Keep west of the singing towers. East of them, machines dream with open eyes.")
            self.state.morale += 1
        elif roll < 0.2 and self.state.crew:
            c = random.choice(self.state.crew)
            c.loyalty = min(100, c.loyalty + 2)
            print(f"{c.name} shares a story. Morale steadies.")

    def spawn_enemy(self) -> None:
        enemy = dict(random.choice(ENEMIES))
        enemy["hp"] += random.randint(-3, 5)
        self.state.current_enemy = enemy
        self.scene("RIGHT", enemy["name"], enemy.get("speech", "It wants what you have."))

    def weapon_damage(self) -> int:
        if "pipe rifle" in self.state.items:
            return 10
        if any("revolver" in item for item in self.state.items):
            return 7
        if "shiv" in self.state.items:
            return 5
        return 3

    def take_damage(self, amount: int) -> None:
        self.state.hp -= amount
        self.state.morale = max(0, self.state.morale - 1)

    def advance_time(self, hours: int) -> None:
        self.state.hour += hours
        while self.state.hour >= 24:
            self.state.hour -= 24
            self.state.day += 1
            self.produce_base_supplies()
            if "solar still" in self.state.items:
                self.state.water += 1
            self.state.radiation = max(0, self.state.radiation - 1)

    def produce_base_supplies(self) -> None:
        for base in self.state.bases:
            if "cistern" in base.rooms:
                base.water += 1
            if "mushroom beds" in base.rooms:
                base.food += 1
        base = self.base_here()
        if base:
            if base.water and self.state.water < 4:
                move = min(base.water, 4 - self.state.water)
                base.water -= move
                self.state.water += move
            if base.food and self.state.food < 3:
                move = min(base.food, 3 - self.state.food)
                base.food -= move
                self.state.food += move

    def check_survival(self) -> None:
        s = self.state
        if s.thirst >= 100:
            self.take_damage(8)
            print("Thirst claws at your kidneys.")
        if s.hunger >= 100:
            self.take_damage(5)
            print("Hunger hollows you.")
        if s.radiation >= 80:
            self.take_damage(4)
            print("Your teeth ache with radiation.")
        if s.stamina <= 0:
            self.take_damage(3)
            s.stamina = 1
            print("Exhaustion drops you to one knee.")
        if s.hp <= 0:
            s.alive = False
            print("\nYou die under the enormous, indifferent sky.")
        if s.current_enemy and s.current_enemy.get("hp", 1) <= 0:
            s.current_enemy = None

    def add_resource(self, resource: str, amount: int) -> None:
        if hasattr(self.state, resource):
            setattr(self.state, resource, getattr(self.state, resource) + amount)
        elif resource in ("pump key", "power core"):
            if resource not in self.state.items:
                self.state.items.append(resource)

    def after_enemy(self, enemy: dict) -> None:
        marker = enemy.get("after")
        if marker == "pump_key":
            self.add_resource("pump key", 1)
            self.state.quest_step = max(self.state.quest_step, 3)
            self.scene("LEFT", "Graveglass Mine", "In the mutant nest lies a brass key tagged PUMP ACCESS. It is warm, as if recently loved.")
        elif marker == "power_core":
            self.add_resource("power core", 1)
            self.state.quest_step = max(self.state.quest_step, 5)
            self.scene("RIGHT", "Power Core", "A blue sun no bigger than your fist. Every shadow leans away from it.")
        elif marker == "vault_guard":
            self.state.flags["vault_guard_defeated"] = True
            self.state.quest_step = max(self.state.quest_step, 6)
            self.site_vault()
        elif marker == "court_broken":
            self.state.flags["court_broken"] = True
            self.state.morale += 8
            self.scene("LEFT", "Freed Captive", "Tell Kinder Camp the smoke is done. Tell them the road has one less nightmare.")
        elif enemy["name"] == "raider pack":
            self.state.flags["kinder_saved"] = True
            self.state.quest_step = max(self.state.quest_step, 2)
            self.scene("RIGHT", "Mako", "You stood when the dust came teeth-first. I can fix engines, guns, and sometimes people.")

    def can_pay(self, req: dict[str, int]) -> bool:
        return all(getattr(self.state, k) >= v for k, v in req.items())

    def pay(self, req: dict[str, int]) -> None:
        for k, v in req.items():
            setattr(self.state, k, getattr(self.state, k) - v)

    def missing(self, req: dict[str, int]) -> str:
        return ", ".join(f"{k} {v - getattr(self.state, k)}" for k, v in req.items() if getattr(self.state, k) < v)

    def tile(self) -> str:
        return self.world[self.state.y][self.state.x]

    def site_here(self) -> str | None:
        return self.locations.get((self.state.x, self.state.y))

    def base_here(self) -> Base | None:
        for base in self.state.bases:
            if base.x == self.state.x and base.y == self.state.y:
                return base
        return None

    def base_rooms_here(self) -> list[str]:
        base = self.base_here()
        return base.rooms if base else []

    def reveal(self, radius: int | None = None) -> None:
        s = self.state
        r = radius or VISION_START
        if any(c.name == "Sable" for c in s.crew):
            r += 1
        if "signal mast" in s.items:
            r += 1
        for y in range(max(0, s.y - r), min(WORLD_H, s.y + r + 1)):
            for x in range(max(0, s.x - r), min(WORLD_W, s.x + r + 1)):
                s.discovered[y][x] = True

    def save(self) -> None:
        data = asdict(self.state)
        SAVE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Saved to {SAVE_FILE}.")

    def load(self) -> None:
        if not SAVE_FILE.exists():
            print("No save file.")
            return
        data = json.loads(SAVE_FILE.read_text(encoding="utf-8"))
        data["crew"] = [Crew(**c) for c in data.get("crew", [])]
        data["bases"] = [Base(**b) for b in data.get("bases", [])]
        self.state = GameState(**data)
        print(f"Loaded {SAVE_FILE}.")

    def clear(self) -> None:
        if sys.stdout.isatty():
            os.system("cls" if os.name == "nt" else "clear")

    def print_wrapped(self, text: str) -> None:
        print(textwrap.fill(text, width=min(92, shutil.get_terminal_size((100, 24)).columns)))

    def scene(self, side: str, speaker: str, text: str) -> None:
        width = min(96, shutil.get_terminal_size((100, 24)).columns)
        bubble_width = min(46, max(32, width // 2 - 4))
        lines = textwrap.wrap(text, bubble_width)
        print()
        for i, line in enumerate(lines):
            label = f"{speaker}: " if i == 0 else " " * (len(speaker) + 2)
            out = (label + line).ljust(bubble_width + len(label))
            if side.upper() == "RIGHT":
                out = out.rjust(width)
            print(out)
            if not self.state.fast_text and sys.stdout.isatty():
                time.sleep(0.08)
        print()

    def crew_line(self, c: Crew) -> str:
        lines = {
            "scout": "The dunes repeat, but not perfectly. Tracks tell on everyone.",
            "mechanic": "Anything built after the end is honest. Ugly, maybe. Honest.",
            "medic": "Drink before you are thirsty. Apologize before you are dying.",
            "lorekeeper": "A map is a story pretending to be geometry.",
        }
        return lines.get(c.role, "Still here. Still breathing.")


def main() -> None:
    game = RedDunes()
    game.run()


if __name__ == "__main__":
    main()
