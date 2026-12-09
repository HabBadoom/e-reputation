"""Words left out of the word cloud: grammar words of French, English, Arabic and Darija
(Arabic script and arabizi), plus web noise. The brand's own names are removed by the caller.
Only words of 3 characters or more reach this list (shorter ones are dropped upstream)."""


def _w(s: str) -> list[str]:
    return s.split()


FR = _w("""les des une est pas que qui pour par sur avec dans aux ces ses son sont mais ont
plus tout tous toute toutes elle elles ils nous vous leur leurs cette cet comme fait faire
etre être avoir été très bien encore aussi alors donc car sans sous entre vers chez peu
même meme quand quoi dont ici rien deux trois oui non moi toi lui eux celui celle ceux
était avait sera avez avons suis êtes etait fois depuis avant après apres pendant notre
votre nos vos mes tes ton mon une deja déjà the and""")

EN = _w("""the and for are but not you all any can had her was one our out has him his how
its may new now old see two way who did get got just like from this that with have they
will your what when there their about would which into than then them these some more
very also only been were said such""")

AR = _w("""في من على إلى الى عن مع هذا هذه ذلك التي الذي الذين كان كانت يكون لكن لان لأن
أن ان إن او أو ثم قد لقد كل بعد قبل عند حتى هو هي هم نحن انا أنا انت أنت ما لا لم لن
غير بين ايضا أيضا فقط كما منذ حول عليه عليها فيها فيه منها منه""")

DARIJA = _w("""واش راه راهي راني راك كاين كاينة بزاف شوية باش علاش كيفاش وين ماشي خلاص
هاذ هاذي هادا هادي تاع نتاع ديال يعني والله wach rah rahi rani kayen bezaf bzaf chwiya
bach 3lach kifach win machi khlas hadi hada ta3 nta3 ya3ni wallah lah""")

WEB = _w("""http https www com html php amp quot nbsp""")

STOPWORDS = frozenset(w.lower() for w in FR + EN + AR + DARIJA + WEB)
