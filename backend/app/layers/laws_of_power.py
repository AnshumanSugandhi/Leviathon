"""Canonical 48 Laws of Power lookup — exact titles + one-line principles."""

LAWS_OF_POWER: dict[int, tuple[str, str]] = {
    1: (
        "Never Outshine the Master",
        "Always make those above you feel comfortably superior; hide your talents when they threaten insecure superiors.",
    ),
    2: (
        "Never Put Too Much Trust in Friends, Learn How to Use Enemies",
        "Friends betray more quickly from envy; a former enemy knows your value and will prove loyal to prove themselves.",
    ),
    3: (
        "Conceal Your Intentions",
        "Keep people off-balance and in the dark by never revealing the purpose behind your actions.",
    ),
    4: (
        "Always Say Less Than Necessary",
        "Powerful people impress and intimidate by saying less; the more you speak, the more you reveal.",
    ),
    5: (
        "So Much Depends on Reputation — Guard It with Your Life",
        "Reputation is the cornerstone of power; build it carefully, defend it ferociously, never let it slip.",
    ),
    6: (
        "Court Attention at All Costs",
        "Everything is judged by appearance; what is unseen counts for nothing. Stand out, be conspicuous, make yourself a magnet for attention.",
    ),
    7: (
        "Get Others to Do the Work for You, But Always Take the Credit",
        "Use the wisdom, knowledge, and labor of others to advance your cause; your helpers remain invisible, you reap the glory.",
    ),
    8: (
        "Make Other People Come to You — Use Bait if Necessary",
        "Force the opponent to abandon their plan and come to your terms using irresistible bait instead of chasing them.",
    ),
    9: (
        "Win Through Your Actions, Never Through Argument",
        "Any momentary triumph from argument is a Pyrrhic victory; demonstrate your point through deeds, not words.",
    ),
    10: (
        "Infection: Avoid the Unhappy and Unlucky",
        "Misfortune is contagious; associate with the happy and fortunate to draw their energy and luck toward you.",
    ),
    11: (
        "Learn to Keep People Dependent on You",
        "To maintain independence, always be needed and wanted; the more people rely on you, the freer you are.",
    ),
    12: (
        "Use Selective Honesty and Generosity to Disarm Your Victim",
        "A single sincere act of honesty or generosity covers a multitude of deceptions; the mark lowers their guard.",
    ),
    13: (
        "When Asking for Help, Appeal to People's Self-Interest, Never to Their Mercy or Gratitude",
        "People act from self-interest; frame your request so they see how helping you benefits them directly.",
    ),
    14: (
        "Pose as a Friend, Work as a Spy",
        "Knowing your rival's intentions gives you the upper hand; use social charm to extract secrets they would never voluntarily reveal.",
    ),
    15: (
        "Crush Your Enemy Totally",
        "A half-crushed enemy recovers and seeks revenge; total destruction leaves no future threat.",
    ),
    16: (
        "Use Absence to Increase Respect and Honor",
        "Too much circulation devalues you; temporary withdrawal makes people appreciate your presence more.",
    ),
    17: (
        "Keep Others in Suspended Terror: Cultivate an Air of Unpredictability",
        "Predictability gives others control over you; deliberate unpredictability keeps them off-balance and cautious.",
    ),
    18: (
        "Do Not Build Fortresses to Protect Yourself — Isolation Is Dangerous",
        "Fortresses cut you off from intelligence and allies; stay in the crowd, circulate, find safety in numbers.",
    ),
    19: (
        "Know Who You're Dealing With — Do Not Offend the Wrong Person",
        "Some people are disproportionately dangerous; assess the landscape before you act or speak.",
    ),
    20: (
        "Do Not Commit to Anyone",
        "Independence is power; the moment you commit, you lose leverage. Stay above the fray, courted by all sides.",
    ),
    21: (
        "Play a Sucker to Catch a Sucker — Seem Dumber Than Your Mark",
        "Make your victims feel smart; they will never suspect they are being manipulated.",
    ),
    22: (
        "Use the Surrender Tactic: Transform Weakness into Power",
        "When weaker, surrender strategically; it buys time, disarms the victor, and lets you regroup for a counterstrike.",
    ),
    23: (
        "Concentrate Your Forces",
        "Conserve energy by focusing on a single decisive point; intensity beats dispersion every time.",
    ),
    24: (
        "Play the Perfect Courtier",
        "Master the art of indirection; flatter superiors, avoid arrogance, speak well of others, never appear to try too hard.",
    ),
    25: (
        "Re-Create Yourself",
        "Do not accept the roles society assigns; forge a new identity that commands attention and resists categorization.",
    ),
    26: (
        "Keep Your Hands Clean",
        "Use intermediaries for dirty work; plausible deniability preserves your reputation while others take the fall.",
    ),
    27: (
        "Play on People's Need to Believe to Create a Cultlike Following",
        "Offer a cause, a promise of salvation; people crave belief — give them a vague, all-encompassing vision to follow.",
    ),
    28: (
        "Enter Action with Boldness",
        "Hesitation creates doubt; bold action inspires confidence and masks deficiencies. Better to ask forgiveness than permission.",
    ),
    29: (
        "Plan All the Way to the End",
        "The ending is everything; think through every consequence to the final move so no surprise derails you.",
    ),
    30: (
        "Make Your Accomplishments Seem Effortless",
        "Hide the sweat, the struggle, the clever tricks; the illusion of natural genius amplifies your power.",
    ),
    31: (
        "Control the Options: Get Others to Play with the Cards You Deal",
        "Frame the choices so your opponents pick the path you want; they feel free, you control the outcome.",
    ),
    32: (
        "Play to People's Fantasies",
        "Truth is often harsh; the fantasy is seductive. Tap into what people desperately want to believe.",
    ),
    33: (
        "Discover Each Man's Thumbscrew",
        "Everyone has a weakness — an insecurity, an uncontrollable emotion, a need; find it and you own the lever.",
    ),
    34: (
        "Be Royal in Your Own Fashion: Act Like a King to Be Treated Like One",
        "Self-respect commands respect from others; carry yourself with dignity and others will mirror it back.",
    ),
    35: (
        "Master the Art of Timing",
        "Never seem hurried; patience creates the illusion of control. Strike when the moment is ripe, not a moment before.",
    ),
    36: (
        "Disdain Things You Cannot Have: Ignoring Them Is the Best Revenge",
        "Acknowledging a slight gives it power; contemptuous indifference makes it vanish and shows superiority.",
    ),
    37: (
        "Create Compelling Spectacles",
        "Striking imagery and grand gestures bypass reason and speak directly to emotion; the spectacle becomes the message.",
    ),
    38: (
        "Think as You Like But Behave Like Others",
        "Conform outwardly to avoid persecution; your inner freedom remains intact while you navigate safely.",
    ),
    39: (
        "Stir Up Waters to Catch Fish",
        "Calm waters hide nothing; provoke emotional reactions to force opponents to reveal their hand.",
    ),
    40: (
        "Despise the Free Lunch",
        "What is free carries hidden obligations; pay full price to stay clear of manipulation and guilt.",
    ),
    41: (
        "Avoid Stepping into a Great Man's Shoes",
        "Following a legend invites comparison you cannot win; forge your own path and establish a new standard.",
    ),
    42: (
        "Strike the Shepherd and the Sheep Will Scatter",
        "Identify the source of trouble — the leader, the instigator — and neutralize them; the group dissolves without its anchor.",
    ),
    43: (
        "Work on the Hearts and Minds of Others",
        "Coercion breeds resistance; seduction wins loyalty. Make people want to follow you voluntarily.",
    ),
    44: (
        "Disarm and Infuriate with the Mirror Effect",
        "Mirror your enemy's actions exactly; it confuses them, mocks their strategy, and forces them to react to themselves.",
    ),
    45: (
        "Preach the Need for Change, But Never Reform Too Much at Once",
        "People praise reform in theory but resist it in practice; introduce change gradually under the guise of tradition.",
    ),
    46: (
        "Never Appear Too Perfect",
        "Perfection breeds envy and silent enemies; a small, deliberate flaw makes you human and approachable.",
    ),
    47: (
        "Do Not Go Past the Mark You Aimed For; In Victory, Learn When to Stop",
        "Overreaching turns triumph into disaster; the moment of victory is the moment to stop and consolidate.",
    ),
    48: (
        "Assume Formlessness",
        "Rigidity makes you a fixed target; fluidity lets you adapt, evade, and survive. Be water — shapeless, unpredictable, unstoppable.",
    ),
}


def get_law_title(law_num: int) -> str | None:
    """Return the exact official title for a law number, or None if invalid."""
    entry = LAWS_OF_POWER.get(law_num)
    return entry[0] if entry else None


def get_law_principle(law_num: int) -> str | None:
    """Return the one-line core principle for a law number, or None if invalid."""
    entry = LAWS_OF_POWER.get(law_num)
    return entry[1] if entry else None


def get_law_full(law_num: int) -> tuple[str, str] | None:
    """Return (title, principle) tuple for a law number, or None if invalid."""
    return LAWS_OF_POWER.get(law_num)


def format_law_constraint(law_num: int) -> str:
    """Return a hard-constraint prompt block for the given law number."""
    entry = LAWS_OF_POWER.get(law_num)
    if not entry:
        return ""
    title, principle = entry
    return (
        f"48 LAWS ANCHOR — HARD CONSTRAINT:\n"
        f"- This episode is Law {law_num}: \"{title}\".\n"
        f"- Core principle: {principle}\n"
        f"- The story MUST embody this specific law — do NOT confuse it with any other law.\n"
        f"- The final payoff MUST explicitly demonstrate this law's mechanism in action."
    )