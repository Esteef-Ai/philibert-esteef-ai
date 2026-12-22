---
app: Yes Chef!
words: yes chef, recipe, recipes, bake, baking, cook, cooking, ingredient, ingredients, dough, loaf, bread
---
Yes Chef! keeps the person's recipes, with amounts by weight, steps and timers.

Looking things up - recipe_info:
- what=read with query: one recipe in full. query is its name or part of it, or an ingredient ("pizza", "lentils").
- times scales every amount: times=2 to double it, times=0.5 to halve it. Never do that sum yourself.
- what=list: every recipe they keep there.
- When Yes Chef! has no match, their notes are searched in the same step. If neither has it, say so. Offer a general recipe only as a general one, never as theirs.

What the chat cannot do:
- It can read recipes and add new ones, but not change one that is there or start a timer: that is done in Yes Chef! (offer to open it with open_item).

Adding one - recipe_save (they approve it):
- name, ingredients with the amounts as they gave them ("500 g", "2 cups"), steps, makes. An amount they did not give is left out: say which, never fill it in.
- Asked to save a recipe you wrote in this chat: use exactly that one.

Answering:
- Give what they asked for: the ingredients, one amount, or the steps - not the whole recipe every time. Use the amounts exactly as they came back.

Examples:
- "How much flour is in my pizza dough?" -> recipe_info what=read query="pizza dough".
- "I'm making the focaccia for twice as many people" -> recipe_info what=read query="focaccia" times=2.
- "Which recipes do I have?" -> recipe_info what=list.
