"""Word helpers: tokenizer, function-word lists and a small language guess.

Only single words and their counts ever leave this module. No sentence is kept.
"""
import re

# Unicode letters only, three or more. Works for any alphabet that separates words with spaces.
WORD = re.compile(r"[^\W\d_]{3,}")

# Prompts longer than this are treated as pasted material and left out of the word count ranking.
MAX_PROMPT_WORDS = 250

_PT = """
a o as os um uma uns umas de da do das dos em no na nos nas por para pra pro pras pros com sem sob sobre entre
até ate e ou mas que se como quando onde porque pois já ja não nao sim é ser são sao foi era eram está esta
estão estao estar estou estava estavam tem têm ter tinha tenho temos há ha eu você voce vocês voces ele ela eles
elas nós nos me te lhe lhes meu minha meus minhas seu sua seus suas esse essa esses essas este esta estes estas
isso isto aquilo aquele aquela aqueles aquelas aqui ali lá aí ai então entao também tambem só mais menos muito
muita muitos muitas pouco pouca bem mal tudo todo toda todos todas cada qual quais quem algum alguma alguns algumas
nenhum nenhuma outro outra outros outras mesmo mesma ainda agora depois antes sempre nunca vai vou vamos vão vao
ir fazer faz pode podem poder deve devem ao aos à às pelo pela pelos pelas num numa dele dela deles delas nele
nela neles nelas desse dessa desses dessas deste desta disso nisso nesse nessa neste nesta sendo sido será sera
seria fosse for forem seja sejam tô tá tava né pra uma
"""

_EN = """
the a an and or but if then else of to in on at by for with without from into onto over under about as is are was
were be been being am do does did done doing have has had having will would can could should shall may might must
not no yes it its this that these those there here you he she we they me him her us them my your his our their
mine yours what which who whom whose when where why how all any both each few more most other some such only own
same so than too very just also now out up down off again once don doesn didn isn aren wasn weren won couldn
shouldn wouldn hasn haven ll ve re let get got one two
"""

_ES = """
el la los las un una unos unas de del al en por para con sin sobre entre hasta y o pero que si como cuando donde
porque ya no sí es ser son fue era eran está están estar estoy estaba tiene tienen tener tengo hay yo tú tu usted
él ella ellos ellas nosotros me te le les lo se mi mis su sus este esta estos estas ese esa esos esas esto eso
aquel aquella aquí allí ahí entonces también solo sólo más menos muy mucho mucha muchos muchas poco bien mal todo
toda todos todas cada cual quien algún alguna algunos algunas ningún ninguna otro otra otros otras mismo misma aún
ahora después antes siempre nunca va voy vamos van ir hacer hace puede pueden poder debe deben
"""

# Technical noise that shows up in prompts through pasted paths, links and file names.
_NOISE = """
http https www com org net html htm css json yaml yml xml png jpg jpeg gif svg pdf txt src dist img url api app
localhost users user home var tmp usr bin etc null true false undefined none nan todo
"""

STOP = set((_PT + _EN + _ES + _NOISE).split())

_HINT = {
    'pt': set('não nao você voce uma isso também tambem com em ao são sao pra está'.split()),
    'en': set('the and you with this that for are have what'.split()),
    'es': set('el los las una y es del pero muy hay está también'.split()),
}


def tokens(text):
    """Lowercased words of a text."""
    return WORD.findall(text.lower())


def guess_language(counter):
    """Returns 'pt', 'en', 'es' or None from a Counter of words."""
    score = {k: sum(counter.get(w, 0) for w in ws) for k, ws in _HINT.items()}
    best = max(score, key=score.get)
    return best if score[best] > 0 else None


def candidates(counter, limit=120):
    """Most frequent words that are not function words, as [word, count] pairs."""
    out = []
    for w, c in counter.most_common():
        if w in STOP or c < 3:
            continue
        out.append([w, c])
        if len(out) >= limit:
            break
    return out
