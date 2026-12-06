"""English titles, descriptions and tags for the Phase V templates and composed quests (Phase VI directions
write their own). Fixed text over the story facts, no translation model; it says only what the story shows."""
from __future__ import annotations

from engines.blocky.directions import NAME_EN, WORLD_EN

TPL_EN = {
    "bridge": ("The Block Bridge", "A treasure chest waits across the river, so the friends build a bridge of blocks and cross together."),
    "key": ("Who Found the Key?", "The house key is lost. A pet friend searches until it finds it, and they open the door together."),
    "race": ("The Colourful Cart Race", "A fun cart race. One cart stops, a friend goes back to push it, and everyone finishes together."),
    "train": ("The Little Train Trip", "A little train stops to pick up a friend and a present, and the trip goes on together."),
    "house": ("Let's Build a House Together", "The tower falls down, so the friends build a strong base first and finish the block house together."),
    "sort": ("The Colour Puzzle", "Every coloured block goes on the square of the same colour... and a star appears."),
    "hat": ("The Naughty Flying Hat", "A playful friend jumps up and grabs a hat, and a funny chase begins that ends with the hat on a jelly friend's head."),
    "gift": ("The Moving Present", "A present moves all by itself! The friends open it and a jelly friend jumps out with balloons."),
    "trampoline": ("The Big Jump", "A jelly friend tries to jump up to the star, gets dizzy, and a friend helps until it catches it."),
    "chick": ("Little Chick Finds Home", "A little lost chick is guided back to the nest, where its mother is waiting."),
    "ball": ("The Runaway Ball", "A pet plays with a ball that rolls far away; a friend brings it back and they play together."),
    "machine": ("Tik's Amazing Machine", "Tik turns the machine on and out comes a puff of smoke! A friend adds the missing piece and the machine makes a surprise."),
    "rocket": ("The Block Rocket", "Tik and a friend build a rocket out of blocks, then launch a little toy rocket into the sky."),
}
CAT_TAGS_EN = {"adventure": ["adventure", "teamwork"], "race": ["race", "vehicles"], "build": ["building", "blocks", "puzzle"],
               "comedy": ["funny", "comedy"], "animals": ["animals", "pets"], "robots": ["robot", "inventions"]}
GOAL_EN = {"star": "star", "gem": "gem", "cake": "cake", "gift": "present", "balloon": "balloon", "apple": "apple", "egg": "golden egg",
           "flag": "flag", "fish": "fish", "ball": "ball"}
END_EN = {"share": "share it", "dance": "dance together", "celebrate": "celebrate", "bubbles": "celebrate with bubbles",
          "wave": "wave goodbye"}


def english(spec: dict) -> dict:
    """title_en, description_en, tags_en for a spec that has none."""
    if spec.get("title_en"):
        return {}
    tags = CAT_TAGS_EN.get(spec["category"], []) + ["kids cartoon", "no words", "3D animation", "kids stories"]
    if spec["template"] == "quest":
        pr = spec["parts"]
        h, b, g = NAME_EN[pr["hero"]], NAME_EN[pr["buddy"]], GOAL_EN[pr["goal"]]
        w = WORLD_EN.get(pr["world"], "the meadow")
        titles = [f"{h} and the {g.title()}", f"The {g.title()} in {w[4:].title() if w.startswith('the ') else w}",
                  f"{h} and {b}'s Adventure"]
        title = titles[spec["seed"] % len(titles)]
        desc = f"{h} and {b} spot the {g} in {w}, find a way past the {pr['obstacle'].replace('_', ' ')} together, and {END_EN.get(pr['ending'], 'celebrate')}."
        return {"title_en": title, "description_en": desc, "tags_en": tags + [g, "quest"]}
    t, d = TPL_EN.get(spec["template"], ("A Blocky Adventure", "A short wordless adventure with blocky friends."))
    return {"title_en": t, "description_en": d, "tags_en": tags + [spec["template"]]}


# Phase VII market study (data/research/phase7_sample_*.json, 2026-12-06): among 482 public made-for-kids Shorts the
# 100 most watched per day had a median title of 66 characters and 62% carried an emoji; ours were ~20 characters.
# So the upload title says what happens + one emoji + what the video is. One emoji only; no "viral"/"trending" bait.
EMOJI = {"chain": "⚙️", "course": "🏁", "hideseek": "🙈", "guess": "🎁", "copycat": "🕺", "grow": "🌱", "chase": "💨",
         "build": "🧱", "comedy": "😄", "adventure": "🗺️", "race": "🏁", "robots": "🤖", "animals": "🐾", "vehicles": "🚂"}
FORMAT_AR = "كرتون مكعبات بلا كلام للأطفال"
FORMAT_EN = "Silent Blocky Cartoon for Kids"


def upload_titles(spec: dict) -> tuple[str, str]:
    """Titles for the upload sheet (<= 100 characters, YouTube's limit); the story's own titles stay unchanged."""
    e = EMOJI.get(spec.get("direction") or "", EMOJI.get(spec.get("category", ""), "✨"))
    ar = f"{spec['title']} {e} | {FORMAT_AR}"
    en = f"{spec.get('title_en') or 'A Blocky Adventure'} {e} | {FORMAT_EN}"
    return ar[:100], en[:100]
