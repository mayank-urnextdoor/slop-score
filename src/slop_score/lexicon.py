"""Built-in word and phrase lists.

Each entry is ``(regex, suggestion, weight)``. Regexes are matched
case-insensitively with word boundaries added around them. Weights express how
specific a tell is: ``delve`` is far more characteristic of generated prose
than ``robust``, which is an ordinary engineering word.

These lists are opinionated and incomplete by design. Extend or trim them from
configuration rather than editing this file.
"""

from __future__ import annotations

Entry = tuple[str, str, float]

STOCK_PHRASES: list[Entry] = [
    (
        r"it(?:'|’)?s (?:important|worth|crucial|essential|vital) (?:to (?:note|remember|"
        r"mention|understand|recognize|recognise)|noting|mentioning)( that)?",
        "Cut the throat-clearing and state the point.",
        1.2,
    ),
    (
        r"it is (?:important|worth|crucial|essential|vital) (?:to (?:note|remember|mention|"
        r"understand|recognize|recognise)|noting|mentioning)( that)?",
        "Cut the throat-clearing and state the point.",
        1.2,
    ),
    (
        r"plays? (?:a|an) (?:crucial|pivotal|vital|key|significant|important|central|integral)"
        r" role",
        "Say what it actually does.",
        1.0,
    ),
    (r"(?:is |stands as |serves as )?a testament to", "Name the evidence instead.", 1.2),
    (
        r"(?:unlock|unleash|harness|maximi[sz]e) (?:the |its |your )?(?:full |true )?"
        r"(?:power|potential)",
        "Say what the reader can do with it.",
        1.2,
    ),
    (r"take (?:\w+ ){0,2}to the next level", "Describe the concrete improvement.", 1.0),
    (r"(?:deep[- ]dive|dive (?:deep(?:er)? )?into)", "Use 'look at' or just start.", 0.8),
    (r"embark(?:s|ed|ing)? on (?:a|an|this|your|our) (?:\w+ )?journey", "Use 'start'.", 1.2),
    (
        r"(?:a|an) (?:wide|diverse|broad|vast|rich) (?:range|array|variety|spectrum|selection) of",
        "Name the items, or say 'many'.",
        0.6,
    ),
    (r"in the (?:realm|sphere|landscape|arena) of", "Drop it or name the field plainly.", 1.0),
    (
        r"(?:serves|acts|stands) as (?:a|an) (?:powerful |stark |poignant |timely )?reminder",
        "State the lesson directly.",
        1.0,
    ),
    (
        r"(?:the|this|an?|today(?:'|’)?s) (?:ever[- ]evolving|ever[- ]changing|rapidly "
        r"(?:evolving|changing)|fast[- ]paced) (?:landscape|world|field|environment|era)",
        "Name the specific change you mean.",
        1.2,
    ),
    (r"at the end of the day", "Use 'in the end', or cut it.", 0.6),
    (r"(?:a|the) (?:real |true )?(?:game[- ]changer|paradigm shift)", "Say what changed.", 0.9),
    (
        r"navigat(?:e|es|ed|ing) (?:the )?(?:complexities|intricacies|challenges|nuances|"
        r"landscape|maze|waters) of",
        "Say 'handle' or 'deal with'.",
        1.0,
    ),
    (r"foster(?:s|ed|ing)? a (?:sense|culture|spirit) of", "Say what people actually do.", 0.8),
    (r"shed(?:s|ding)? (?:some )?light on", "Use 'explain' or 'show'.", 0.6),
    (r"it(?:'|’)?s no (?:secret|surprise|wonder) that", "Cut it; just make the claim.", 0.8),
    (
        r"(?:a|the) (?:crucial|vital|key|essential) (?:aspect|component|element) of",
        "Be specific.",
        0.6,
    ),
    (
        r"not only (?:\w+ ){1,8}?but also",
        "Often padding. Try a plain 'and', or two sentences.",
        0.5,
    ),
    (
        r"(?:it(?:'|’)?s|is|are|was|were) not (?:just|only|merely|simply|about) "
        r"[^.!?\n]{1,60}?[,;:—–-]+ ?(?:it(?:'|’)?s|they(?:'|’)?re|but|rather)",
        "The 'it's not X, it's Y' reversal is a strong tell. State Y directly.",
        1.4,
    ),
    (
        r"(?:whether you(?:'|’)?re|whether you are) (?:a|an) [^,.\n]{1,40}? or (?:a|an|just)",
        "Write for one reader.",
        0.8,
    ),
    (
        r"(?:let(?:'|’)?s|let us) (?:break (?:it|this|that) down|take a (?:closer|deeper) look|"
        r"explore|unpack)",
        "Skip the announcement and start.",
        0.8,
    ),
    (r"(?:with|by) (?:its|their) (?:unique|distinctive|perfect) blend of", "Be concrete.", 0.9),
    (
        r"(?:in|for) (?:an|this) increasingly (?:\w+ )?(?:world|landscape|society)",
        "Name the trend, or cut it.",
        1.0,
    ),
    (
        r"(?:the )?(?:possibilities|options) are (?:endless|limitless)",
        "Give two real examples.",
        1.2,
    ),
    (r"(?:a|the) (?:double-edged sword|perfect storm)", "Use a literal description.", 0.6),
    (r"(?:a|this) (?:delicate|fine) balance", "Say which two things are in tension.", 0.6),
    (r"(?:rest assured|needless to say)", "Cut it.", 0.8),
]

LLM_VOCABULARY: list[Entry] = [
    (r"delv(?:e|es|ed|ing)", "Use 'look at', 'examine', or 'dig into'.", 1.5),
    (r"tapestr(?:y|ies)", "Use 'mix' or 'range', or be specific.", 1.5),
    (r"testament", "Use 'proof' or 'sign'.", 1.0),
    (r"multifaceted", "Use 'complex' or list the facets.", 1.0),
    (r"intricac(?:y|ies)|intricate(?:ly)?", "Use 'detail' or 'complex'.", 0.7),
    (r"nuanced", "Use 'subtle', or show the nuance.", 0.5),
    (r"pivotal", "Use 'key' or 'central'.", 0.8),
    (r"meticulous(?:ly)?", "Use 'careful'.", 0.8),
    (r"seamless(?:ly)?", "Use 'smooth', or drop it.", 0.7),
    (r"robust(?:ly|ness)?", "Use 'reliable' or 'strong', or say how.", 0.3),
    (r"leverag(?:e|es|ed|ing)", "Use 'use'.", 0.6),
    (r"harness(?:es|ed|ing)?", "Use 'use'.", 0.5),
    (r"foster(?:s|ed|ing)?", "Use 'encourage' or 'build'.", 0.6),
    (r"elevat(?:e|es|ed|ing)", "Use 'improve' or 'raise'.", 0.6),
    (r"realms?", "Use 'area' or 'field'.", 0.8),
    (r"landscapes?", "Use 'field', 'market', or 'situation'.", 0.5),
    (r"paramount", "Use 'most important'.", 0.8),
    (r"embark(?:s|ed|ing)?", "Use 'start'.", 0.8),
    (r"bustling", "Cut it, or describe what is happening.", 1.0),
    (r"vibrant", "Cut it, or be specific.", 0.6),
    (r"showcas(?:e|es|ed|ing)", "Use 'show'.", 0.6),
    (r"underscor(?:e|es|ed|ing)", "Use 'show' or 'stress'.", 0.7),
    (r"holistic(?:ally)?", "Use 'complete' or 'whole'.", 0.8),
    (r"synerg(?:y|ies|istic)", "Say how the parts help each other.", 1.0),
    (r"transformative", "Say what changes.", 0.7),
    (r"groundbreaking", "Say what is new.", 0.8),
    (r"cutting[- ]edge", "Use 'new', or name the feature.", 0.6),
    (r"unparall?eled", "Back it up or cut it.", 0.8),
    (r"endeavou?rs?", "Use 'effort' or 'project'.", 0.7),
    (r"myriad", "Use 'many'.", 0.8),
    (r"plethora", "Use 'many' or 'lots'.", 0.9),
    (r"crucial(?:ly)?", "Use 'important', or show why it matters.", 0.4),
    (r"comprehensive", "Say what it covers.", 0.4),
    (r"utili[sz](?:e|es|ed|ing|ation)", "Use 'use'.", 0.5),
    (r"facilitat(?:e|es|ed|ing)", "Use 'help' or 'enable'.", 0.4),
    (r"streamlin(?:e|es|ed|ing)", "Use 'simplify'.", 0.4),
    (r"empower(?:s|ed|ing|ment)?", "Use 'let' or 'help'.", 0.6),
    (r"resonat(?:e|es|ed|ing)", "Say how readers react.", 0.6),
    (r"commendable", "Use 'good', or say why.", 0.8),
    (r"noteworthy", "Show why it is worth noting.", 0.6),
    (r"beacon", "Use a literal description.", 1.0),
    (r"symphony", "Use a literal description.", 1.0),
    (r"labyrinth(?:ine)?", "Use 'maze' or 'complicated'.", 0.8),
    (r"ever[- ](?:evolving|changing)", "Name the change.", 1.0),
    (r"unwavering", "Use 'steady' or 'firm'.", 0.8),
    (r"invaluable", "Use 'very useful', or say why.", 0.5),
    (r"captivat(?:e|es|ed|ing)", "Use 'interesting', or show it.", 0.7),
    (r"boast(?:s|ed|ing)", "Use 'has'.", 0.5),
    (r"enhanc(?:e|es|ed|ing|ement)", "Use 'improve'.", 0.3),
]

HEDGES: list[Entry] = [
    (
        r"(?:could|might|may|can) (?:potentially|possibly|perhaps|conceivably)",
        "Stacked hedge.",
        2.0,
    ),
    (r"(?-i:may)", "", 1.0),
    (r"might", "", 1.0),
    (r"perhaps", "", 1.0),
    (r"possibly", "", 1.0),
    (r"potentially", "", 1.0),
    (r"arguably", "", 1.0),
    (r"somewhat", "", 1.0),
    (r"relatively", "", 0.7),
    (r"fairly", "", 0.7),
    (r"generally", "", 0.7),
    (r"typically", "", 0.5),
    (r"likely", "", 0.5),
    (r"(?:it )?(?:seems|appears) (?:to|that|like)", "", 1.0),
    (r"tends? to", "", 0.7),
    (r"to (?:some|a certain|a large) (?:extent|degree)", "", 1.2),
    (r"in (?:some|many|most|certain) cases", "", 1.0),
    (r"it (?:could|can|may|might) be argued", "", 1.5),
    (r"(?:kind|sort) of", "", 0.7),
    (r"more or less", "", 1.0),
]

FILLER_TRANSITIONS: list[Entry] = [
    (r"moreover", "Usually removable; the next sentence already adds to the last.", 1.0),
    (r"furthermore", "Usually removable.", 1.0),
    (r"additionally", "Usually removable, or use 'also' mid-sentence.", 1.0),
    (r"in addition", "Usually removable.", 0.8),
    (r"notably", "Cut it; if it is notable, the content shows it.", 1.0),
    (r"importantly", "Cut it; show why it matters.", 1.0),
    (r"crucially", "Cut it.", 1.0),
    (r"interestingly(?: enough)?", "Cut it; let the reader decide.", 1.0),
    (r"essentially", "Usually removable.", 0.8),
    (r"ultimately", "Usually removable.", 0.8),
    (r"consequently", "Use 'so'.", 0.6),
    (r"subsequently", "Use 'then' or 'later'.", 0.6),
    (r"(?:with )?that (?:being )?said", "Use 'but', or cut it.", 0.8),
    (r"indeed", "Cut it.", 0.8),
    (r"thus", "Use 'so'.", 0.5),
    (r"hence", "Use 'so'.", 0.5),
    (r"overall", "Cut it, or end with the specific takeaway.", 0.6),
    (r"(?:first|second|third|last)ly", "Use 'first', 'second', or a list.", 0.6),
    (r"in essence", "Cut it.", 0.8),
    (r"as such", "Use 'so', or cut it.", 0.6),
]

OPENERS: list[Entry] = [
    (
        r"in today(?:'|’)?s (?:[\w-]+ ){0,3}(?:world|age|era|landscape|environment|society|market)",
        "Open with your actual point, not the state of the world.",
        1.5,
    ),
    (
        r"in (?:the|an|this) (?:ever[- ]evolving|ever[- ]changing|rapidly (?:evolving|changing)|"
        r"fast[- ]paced|modern|digital) (?:world|landscape|field|era|age)",
        "Open with your actual point.",
        1.5,
    ),
    (
        r"have you ever (?:wondered|thought|asked yourself|struggled)",
        "Skip the rhetorical hook.",
        1.2,
    ),
    (
        r"(?:imagine|picture) (?:a world|this|a scenario)",
        "Skip the hypothetical; state the problem.",
        1.0,
    ),
    (
        r"(?:certainly|absolutely|of course|sure thing|great question)[!,.]",
        "Chat-style acknowledgement; cut it.",
        1.5,
    ),
    (
        r"(?:let(?:'|’)?s|let us) (?:dive|delve|jump|get started|explore|take a look)",
        "Skip the announcement and start.",
        1.0,
    ),
    (r"when it comes to", "Name the subject directly.", 0.8),
    (
        r"(?:are you|do you find yourself) (?:looking|struggling|tired|wondering)",
        "Cut the hook.",
        1.0,
    ),
    (
        r"as (?:a|an) (?:large language model|ai(?: language model)?)",
        "Remove assistant boilerplate.",
        2.0,
    ),
]

CLOSERS: list[Entry] = [
    (r"in (?:conclusion|summary|closing)", "End on the last real point instead.", 1.2),
    (
        r"to (?:sum (?:it )?up|summari[sz]e|wrap (?:it |things )?up|conclude)",
        "End on the last real point.",
        1.0,
    ),
    (r"all in all", "Cut it.", 1.0),
    (
        r"by (?:following|understanding|implementing|leveraging|using|applying) (?:these|this|the)"
        r" (?:\w+ ){0,3}(?:steps|tips|strategies|practices|techniques|guide)",
        "Cut the recap; the reader just read the steps.",
        1.2,
    ),
    (r"(?:remember|keep in mind),", "End on substance.", 0.6),
]

SIGN_OFFS: list[Entry] = [
    (
        r"(?:i )?hope (?:this|that|it) (?:helps|was helpful|is helpful|clears)",
        "Remove chat sign-off.",
        1.5,
    ),
    (
        r"(?:let me know|feel free to (?:reach out|ask|let me know))(?: if)?",
        "Remove chat sign-off.",
        1.2,
    ),
    (r"happy (?:coding|writing|learning|hacking|reading|building)!?", "Remove the sign-off.", 1.2),
    (r"(?:so,? )?what are you waiting for\??", "Remove the sales hook.", 1.2),
    (r"the (?:sky is the limit|future is bright)", "Cut it.", 1.2),
]
