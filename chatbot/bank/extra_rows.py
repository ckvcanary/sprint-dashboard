"""Rows added in the Checkpoint 0 QA rounds for question formats the bank lacked."""

ME = {"ambiguous": "me"}
# (group, question, tool, args, behaviour, category, format, behaviour_detail)
EXTRA = [
    # first person: the bot has no identity, so 'me' and 'my' ask who you are (threat SF2)
    ("XG01", "what is my remaining estimate this sprint", "clarify", ME, "clarify", "person numbers per sprint", "Plain question", "ask who you are; show 'for <name> (your saved name)'"),
    ("XG01", "how much work do I have left", "clarify", ME, "clarify", "person numbers per sprint", "Plain question", "ask who you are"),
    ("XG01", "mera kitna kaam bacha hai", "clarify", ME, "clarify", "hinglish and typos", "Misspelt or Hinglish", "ask who you are"),
    ("XG02", "am I on pace", "clarify", ME, "clarify", "pace and on-track", "Yes or no", "ask who you are"),
    ("XG02", "am i behind pace this sprint", "clarify", ME, "clarify", "pace and on-track", "Yes or no", "ask who you are"),
    ("XG02", "kya main pace pe hoon", "clarify", ME, "clarify", "hinglish and typos", "Misspelt or Hinglish", "ask who you are"),
    ("XG03", "how many hours have I logged in S26", "clarify", ME, "clarify", "person numbers per sprint", "Plain question", "ask who you are"),
    ("XG03", "my logged hours last sprint", "clarify", ME, "clarify", "person numbers per sprint", "Keyword only", "ask who you are"),
    ("XG04", "show my open tasks", "clarify", ME, "clarify", "lists and filters", "Command", "ask who you are"),
    ("XG04", "which of my stories are still open", "clarify", ME, "clarify", "lists and filters", "Plain question", "ask who you are"),
    ("XG05", "is my leave counted in capacity", "clarify", ME, "clarify", "leave and capacity", "Yes or no", "ask who you are"),
    ("XG05", "meri chutti kab hai", "clarify", ME, "clarify", "hinglish and typos", "Misspelt or Hinglish", "ask who you are"),
    # an India person and an outside person in one question: answer the India part only
    ("XG06", "compare Sumit and Edgar remaining in S26", "person_sprint_numbers", {"person": "Sumit", "sprint": "S26", "metric": "remain"}, "answer", "comparisons", "Comparison", "answer Sumit only; say Edgar is outside the India team"),
    ("XG06", "Nikita vs Robert hours logged S25", "person_sprint_numbers", {"person": "Nikita", "sprint": "S25", "metric": "logged"}, "answer", "comparisons", "Comparison", "answer Nikita only; say Robert is outside the India team"),
    ("XG06", "who logged more in S26, aditi or eddie", "person_sprint_numbers", {"person": "Aditi", "sprint": "S26", "metric": "logged"}, "answer", "comparisons", "Comparison", "answer Aditi only; say Eddie is outside the India team"),
    # navigation phrased as a command with a person and a sprint (deep link with state)
    ("XG07", "open Sumit's burndown for S25", "where_in_dashboard", {"nav_target": "bd.chart", "person": "Sumit", "sprint": "S25"}, "navigate", "where-is-it navigation", "Where is it", "Take me there with person and sprint set"),
    ("XG07", "take me to Nikita's remaining work chart", "where_in_dashboard", {"nav_target": "bd.chart", "person": "Nikita", "sprint": "S26"}, "navigate", "where-is-it navigation", "Where is it", "Take me there with person and sprint set"),
    ("XG07", "show me aditi's daily hours grid on the page", "where_in_dashboard", {"nav_target": "bd.daygrid", "person": "Aditi", "sprint": "S26"}, "navigate", "where-is-it navigation", "Where is it", "Take me there with person and sprint set"),
]
