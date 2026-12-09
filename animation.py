"""Reusable, seekable procedural scenes shared by both renderer adapters."""
import html
import re
from pathlib import Path

from monarch import monarch_frame

TEMPLATES = Path(__file__).parent / "templates"

SETTINGS = {
    "dialogue": ("#c8dcd9", "#94aca9", "#ec9e58", """
        <rect x="95" y="160" width="890" height="580" rx="35" fill="#ecf1e7"/>
        <path d="M118 690h844M540 172v550" stroke="#718d8d" stroke-width="16"/>
        <path d="M130 624h130V490h142v184h165V402h88v272h96V530h195v160H130z" fill="#a2c2bd"/>
        <path d="M690 1150h270m-135 0v180" stroke="#405c63" stroke-width="28" stroke-linecap="round"/>
        <rect x="729" y="992" width="186" height="145" rx="12" fill="#547779"/>
        <rect x="748" y="1011" width="148" height="92" rx="6" fill="#b5e8cb"/>
    """),
    "slapstick": ("#44335f", "#80649b", "#f7c568", """
        <path d="M0 0h1080v305Q540 496 0 305z" fill="#6c416c"/>
        <path d="M0 40h250Q248 620 0 1030zM1080 40H830q2 580 250 990z" fill="#932e59"/>
        <path d="M360 370H720l260 880H100z" fill="#f3a570" opacity=".22"/>
        <ellipse cx="535" cy="1118" rx="523" ry="178" fill="#c38491"/>
        <path d="M0 1405h1080M80 1510h920" stroke="#b48baf" stroke-width="8"/>
    """),
    "objects": ("#f0c4aa", "#597e75", "#d8684f", """
        <defs><pattern id="tiles" width="113" height="113" patternUnits="userSpaceOnUse">
        <path d="M0 0h113v113" fill="none" stroke="#a06061" stroke-width="5" opacity=".32"/>
        </pattern></defs>
        <rect width="1080" height="1100" fill="url(#tiles)"/>
        <rect x="165" y="270" width="223" height="295" rx="40" fill="#f7e7c2" stroke="#542f4c" stroke-width="12"/>
        <path d="M220 345v30m106-30v30m-54 44v20" stroke="#542f4c" stroke-width="18" stroke-linecap="round"/>
        <path d="M680 430q78-230 143 0m-89 5q-179-153-168 12m180-18q198-139 172 27" fill="none" stroke="#527c63" stroke-width="24" stroke-linecap="round"/>
        <path d="M645 430h230l-38 130H684z" fill="#b7524e"/>
        <path d="M0 1115h1080m0 124H0" stroke="#fef0ce" stroke-width="22"/>
    """),
}

# Local coordinates place the feet at y=420. Eyes and mouth are reused by every character.
CHARACTERS = {
    "person": """
        <path d="M78 418l30-135m114 135-29-135M80 282l-43 50m179-48 54 44"
              stroke="#27334a" stroke-width="27" stroke-linecap="round"/>
        <rect x="65" y="248" width="168" height="119" rx="54" fill="#e37155"/>
        <path d="M50 156Q44 35 153 38q99 3 98 110v63q-4 86-100 87-98 0-101-87z" fill="#fac78e"/>
        <path d="M48 174Q17 59 83 45q108-53 169 53l-9 68-56-65q-39 60-139 73z" fill="#393149"/>
    """,
    "robot": """
        <path d="M90 416l12-137m112 137-13-137M72 286l-42 45m195-44 42 46m-118-244V48" stroke="#27334a" stroke-width="25" stroke-linecap="round"/>
        <circle cx="149" cy="45" r="20" fill="#e47b68"/>
        <rect x="58" y="233" width="184" height="136" rx="35" fill="#4a8d83"/>
        <rect x="34" y="108" width="232" height="177" rx="36" fill="#75c5aa"/>
        <rect x="54" y="143" width="192" height="100" rx="32" fill="#d2edc8"/>
        <path d="M113 325h72" stroke="#d2edc8" stroke-width="12" stroke-linecap="round"/>
    """,
    "toaster": """
        <path d="M78 418l27-80m112 80-26-80M70 282l-42 39m198-43 46 41"
              stroke="#27334a" stroke-width="26" stroke-linecap="round"/>
        <path d="M83 146v-39q0-61 66-59 67-2 67 59v39z" fill="#ffda91" stroke="#9e553d" stroke-width="14"/>
        <rect x="25" y="138" width="250" height="231" rx="53" fill="#dd6953" stroke="#432d46" stroke-width="9"/>
        <path d="M52 302h194" stroke="#f7a16d" stroke-width="9"/>
        <circle cx="220" cy="332" r="13" fill="#ffdb9d"/>
    """,
    "plug": """
        <path d="M145 307q120 22 46 70t38 47" fill="none" stroke="#413756" stroke-width="24" stroke-linecap="round"/>
        <rect x="86" y="65" width="36" height="87" rx="9" fill="#f6c477"/><rect x="174" y="65" width="36" height="87" rx="9" fill="#f6c477"/>
        <path d="M46 135h207v84q0 96-104 109Q46 305 46 220z" fill="#6f89cc" stroke="#432d46" stroke-width="9"/>
        <path d="M58 156h178" stroke="#ccd2fa" stroke-width="9"/>
    """,
}

MOTIONS = {
    "talk": ("y:-20,rotation:-4", 0.30),
    "think": ("rotation:12,x:24", 0.65),
    "shock": ("scale:1.16,rotation:-13,y:-32", 0.24),
    "jump": ("y:-220,rotation:13", 0.42),
    "fall": ("x:94,y:110,rotation:74", 0.44),
    "spin": ("rotation:720,y:-80", 0.66),
    "dodge": ("x:-100,scaleY:0.73,rotation:-27", 0.38),
}

SPEECH_OFFSET = 0.22
ACTION_OFFSET = 0.20

PROPS = {
    "coffee": ('coffee|espresso|mug', '''
        <path d="M22 30h125v100q0 26-30 26H52q-30 0-30-26z" fill="#faf2d0" stroke="#48354b" stroke-width="9"/>
        <path d="M149 49h17q43 0 42 27-1 35-58 35" fill="none" stroke="#48354b" stroke-width="10"/>
        <path d="M48 13q10-14 3-30m35 30q12-19 2-34m34 34q11-16 6-29" fill="none" stroke="#faf2d0" stroke-width="7" stroke-linecap="round"/>
    '''),
    "boxes": ('props|boxes|cartons|crates', '''
        <rect x="1" y="58" width="145" height="103" rx="8" fill="#df966c" stroke="#48354b" stroke-width="9"/>
        <rect x="119" y="77" width="120" height="84" rx="8" fill="#f3c586" stroke="#48354b" stroke-width="9"/>
        <rect x="68" y="1" width="118" height="83" rx="8" fill="#bf6c60" stroke="#48354b" stroke-width="9"/>
        <path d="M79 67h-14m63-60h-15m65 79h-14" stroke="#fbdb9b" stroke-width="12"/>
    '''),
    "phone": ('phone|handset|tablet', '''
        <rect x="33" y="4" width="113" height="162" rx="20" fill="#433950" stroke="#241c34" stroke-width="8"/>
        <rect x="48" y="23" width="83" height="111" rx="5" fill="#a3d8cd"/>
        <circle cx="89" cy="148" r="6" fill="#e1e9d8"/>
    '''),
}


def pick_prop(story):
    source = " ".join((story.get("premise", ""), *(scene["line"] for scene in story["scenes"])))
    return next((shape for terms, shape in PROPS.values()
                 if re.search(r"\b(?:" + terms + r")\b", source, re.I)), "")


def character(kind, role, x, y):
    return f"""<g transform="translate({x} {y})">
      <g class="{role}"><ellipse cx="150" cy="420" rx="133" ry="22" fill="#172337" opacity=".23"/>
      {CHARACTERS[kind]}
      <g fill="#27334a">
        <ellipse cx="104" cy="190" rx="11" ry="15"/><ellipse cx="192" cy="190" rx="11" ry="15"/>
        <ellipse class="mouth" cx="148" cy="231" rx="19" ry="7"/>
      </g></g></g>"""


def render_html(story, timings, audio_lengths, mixed_audio=False):
    style = story.get("style", "dialogue")
    if style == "generated":
        from generated_art import composition
        return composition(story, timings, audio_lengths, mixed_audio)
    butterfly = style == 'butterfly'
    wall, floor, accent, props = SETTINGS['dialogue' if butterfly else style]
    if butterfly:
        accent = '#f2be76'
    actors = ("toaster", "plug") if style == "objects" else ("person", "robot")
    prop = pick_prop(story)
    sections, commands, tracks = [], [], []
    elapsed = 0.0
    for i, (scene, duration, speech_length) in enumerate(zip(story["scenes"], timings, audio_lengths)):
        current = f"#s{i}"
        speaker = f"{current} .stage .{scene['speaker']}"
        action = scene["action"]
        close = action in ("shock", "think") and i > 0
        y = 665 if style != "slapstick" else 725
        commands += [f'tl.set("{current}", {{visibility:"visible"}}, {elapsed});',
                     f'tl.set("{current}", {{visibility:"hidden"}}, {elapsed + duration});']
        if butterfly:
            art, motions = monarch_frame(action, current, elapsed, duration)
            commands.extend(motions)
        else:
            art = f"""<svg class="stage" viewBox="0 0 1080 1920" aria-hidden="true">
                <g class="camera">
                  <rect x="-200" y="-200" width="1480" height="2350" fill="{wall}"/>
                  <path d="M-200 1100h1480v1080H-200z" fill="{floor}"/>
                  {props}
                  {character(actors[0], 'human', 140, y)}
                  {character(actors[1], 'robot', 632, y - 10)}
                  {f'<g transform="translate(437 970)"><g class="prop">{prop}</g></g>' if prop else ''}
                </g>
              </svg>"""
            transform, motion_duration = MOTIONS[action]
            commands.append(f'tl.to("{speaker}", {{{transform},duration:{motion_duration},'
                            f'ease:"sine.inOut",yoyo:true,repeat:1}}, {elapsed + ACTION_OFFSET});')
            if prop and action in ("fall", "spin", "shock", "dodge"):
                direction = 1 if scene["speaker"] == "human" else -1
                commands.append(f'tl.to("{current} .prop", {{x:{85 * direction},y:-58,rotation:{24 * direction},'
                                f'duration:.36,ease:"sine.inOut",yoyo:true,repeat:1}}, {elapsed + .43});')
            if close:
                focus = "32%" if scene["speaker"] == "human" else "72%"
                commands.append(f'tl.fromTo("{current} .camera", {{scale:1,transformOrigin:"{focus} 53%"}},'
                                f'{{scale:1.23,duration:.32}}, {elapsed});')
        subtitle = html.escape(scene["line"])
        caption = f'<div class="caption {scene["speaker"]}">{subtitle}</div>' if subtitle else ""
        sections.append(f'<section id="s{i}" class="scene">{art}{caption}</section>')
        if speech_length:
            speech_start = elapsed + SPEECH_OFFSET
            if not butterfly:
                commands.append(f'tl.to("{speaker} .mouth", {{scaleY:2.6,duration:.09,yoyo:true,'
                                f'repeat:{max(1, int(speech_length / .09) - 1)},'
                                f'ease:"sine.inOut"}}, {speech_start});')
            if not mixed_audio:
                tracks.append(f'<audio id="a{i}" class="clip" src="voice{i}.wav" data-start="{speech_start}" '
                              f'data-duration="{speech_length}" data-track-index="1"></audio>')
        elapsed += duration
    elapsed = round(elapsed, 6)
    if mixed_audio:
        tracks.append(f'<audio id="soundtrack" class="clip" src="mix.wav" data-start="0" '
                      f'data-duration="{elapsed}" data-track-index="1"></audio>')
    replacements = {"TITLE": html.escape(story["title"]), "DURATION": str(elapsed),
                    "SCENES": "".join(sections), "AUDIO": "".join(tracks),
                    "TIMELINE": "\n".join(commands), "ACCENT": accent}
    return re.sub(r"%%([A-Z]+)%%", lambda match: replacements[match[1]],
                  (TEMPLATES / "episode.html").read_text())
