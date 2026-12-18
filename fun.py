"""Jokes and words for the bottom of the dashboard.

Everything is shuffled once with a fixed seed into one list. The image shows
the next item each hour, so nothing repeats until the whole list is used up.
"""
import random

JOKES = [
    ("Why don't scientists trust atoms?", "Because they make up everything."),
    ("I used to hate facial hair,", "but then it grew on me."),
    ("What do you call a fake noodle?", "An impasta."),
    ("Why did the scarecrow win an award?", "He was outstanding in his field."),
    ("I only know 25 letters of the alphabet.", "I don't know y."),
    ("What do you call cheese that isn't yours?", "Nacho cheese."),
    ("I'm reading a book about anti-gravity.", "It's impossible to put down."),
    ("Why did the bicycle fall over?", "It was two tired."),
    ("What did the ocean say to the beach?", "Nothing, it just waved."),
    ("Why do bees have sticky hair?", "They use honeycombs."),
    ("I told my wife she was drawing her eyebrows too high.", "She looked surprised."),
    ("What do you call a bear with no teeth?", "A gummy bear."),
    ("Why did the math book look sad?", "It had too many problems."),
    ("How does a penguin build its house?", "Igloos it together."),
    ("What's orange and sounds like a parrot?", "A carrot."),
    ("I'm on a seafood diet.", "I see food and I eat it."),
    ("Why don't eggs tell jokes?", "They'd crack each other up."),
    ("What do you call a sleeping dinosaur?", "A dino-snore."),
    ("Why did the coffee file a police report?", "It got mugged."),
    ("What did one wall say to the other?", "I'll meet you at the corner."),
    ("Why can't a nose be 12 inches long?", "Then it would be a foot."),
    ("I'd tell you a construction joke,", "but I'm still working on it."),
    ("What do you call a pile of kittens?", "A meowtain."),
    ("Why did the tomato turn red?", "It saw the salad dressing."),
    ("How do you organize a space party?", "You planet."),
    ("Did you hear about the claustrophobic astronaut?", "He just needed more space."),
    ("What do you call a factory that makes okay products?", "A satisfactory."),
    ("Why was the stadium so cool?", "It was full of fans."),
    ("What's a skeleton's least favorite room?", "The living room."),
    ("What did the janitor say when he jumped out of the closet?", "Supplies!"),
    ("Why do cows wear bells?", "Their horns don't work."),
    ("How do you make a lemon drop?", "Let it fall."),
    ("What do you call a boomerang that won't come back?", "A stick."),
    ("Why did the golfer bring two pairs of pants?", "In case he got a hole in one."),
    ("What did the left eye say to the right eye?", "Between us, something smells."),
    ("What do you call a dog magician?", "A labracadabrador."),
    ("Why did the cookie go to the doctor?", "It felt crumby."),
    ("How do you catch a squirrel?", "Act like a nut."),
    ("Why are ghosts bad liars?", "You can see right through them."),
    ("What do you call a snowman in July?", "A puddle."),
]

WORDS = [
    ("petrichor", "noun", "The earthy smell after rain falls on dry ground."),
    ("sonder", "noun", "Realizing everyone else has a life as complex as yours."),
    ("ephemeral", "adj", "Lasting for a very short time."),
    ("serendipity", "noun", "A happy discovery made by accident."),
    ("mellifluous", "adj", "Sweet and smooth to hear."),
    ("ineffable", "adj", "Too great or strange to put into words."),
    ("sonorous", "adj", "Having a deep, rich sound."),
    ("halcyon", "adj", "Calm, peaceful and happy, often in the past."),
    ("eloquent", "adj", "Fluent and persuasive in speech or writing."),
    ("lugubrious", "adj", "Looking or sounding gloomy."),
    ("obfuscate", "verb", "To make something unclear or confusing."),
    ("ubiquitous", "adj", "Seeming to be everywhere at once."),
    ("quixotic", "adj", "Idealistic in a way that isn't practical."),
    ("sycophant", "noun", "Someone who flatters the powerful to gain favor."),
    ("pernicious", "adj", "Causing harm in a gradual, subtle way."),
    ("equanimity", "noun", "Calmness of mind, especially under pressure."),
    ("loquacious", "adj", "Tending to talk a lot."),
    ("perspicacious", "adj", "Quick to notice and understand things."),
    ("tenacious", "adj", "Holding firmly to a goal; not giving up."),
    ("vicarious", "adj", "Felt through someone else's experience."),
    ("mercurial", "adj", "Prone to sudden, unpredictable mood changes."),
    ("pellucid", "adj", "Transparently clear in style or meaning."),
    ("crepuscular", "adj", "Relating to twilight; active at dawn and dusk."),
    ("susurrus", "noun", "A soft whispering or rustling sound."),
    ("apricity", "noun", "The warmth of the sun in winter."),
    ("defenestrate", "verb", "To throw someone or something out of a window."),
    ("ennui", "noun", "A feeling of listless boredom."),
    ("sanguine", "adj", "Optimistic, especially in a tough situation."),
    ("laconic", "adj", "Using very few words."),
    ("cacophony", "noun", "A harsh mix of loud, clashing sounds."),
    ("bucolic", "adj", "Relating to pleasant countryside life."),
    ("ebullient", "adj", "Overflowing with cheerful energy."),
    ("inchoate", "adj", "Just begun and not yet fully formed."),
    ("sagacious", "adj", "Wise, with good judgment."),
    ("verdant", "adj", "Green with lush plant growth."),
    ("panacea", "noun", "A cure-all for every problem."),
    ("ersatz", "adj", "A cheaper, artificial stand-in for the real thing."),
    ("gregarious", "adj", "Fond of company; sociable."),
    ("truculent", "adj", "Eager to argue or fight."),
    ("palimpsest", "noun", "A page reused after erasing the original, with traces left behind."),
]

ITEMS = [("joke", j) for j in JOKES] + [("word", w) for w in WORDS]


def pick(now):
    """Item for this hour. Walks a fixed shuffle, so no repeats until all are used."""
    order = list(range(len(ITEMS)))
    random.Random(2024).shuffle(order)
    slot = int(now.timestamp() // 3600)
    return ITEMS[order[slot % len(order)]]
