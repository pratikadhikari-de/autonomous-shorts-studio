"""Original vector artwork and seekable motions for a monarch life cycle."""
import html
import math

STAGES = {
    "egg": ("An egg on milkweed", "#163f39", "#689564"),
    "hatch": ("The egg hatches", "#1a5346", "#76a870"),
    "larva": ("Growing and molting", "#25495b", "#7c9f69"),
    "chrysalis": ("Inside the chrysalis", "#183c43", "#5f967e"),
    "emerge": ("The adult emerges", "#35496a", "#c4806e"),
    "adult": ("A life in flight", "#365b72", "#d39461"),
    "lay": ("The next generation", "#36514b", "#b28c65"),
    "death": ("One life ends", "#243248", "#a47471"),
}


def leaf(x, y, scale=1, angle=0, tone="#4d8752"):
    return f'''<g transform="translate({x} {y}) rotate({angle}) scale({scale})">
        <path d="M0 0C135 -138 336 -142 481 -45C363 105 145 151 0 0Z" fill="{tone}" stroke="#244b43" stroke-width="6"/>
        <path d="M8 3Q258 53 478 -45M87 15L172 -65M119 22L228 72M190 27L279 -79M252 26L346 62M325 15L390 -57"
              fill="none" stroke="#aad584" stroke-opacity=".66" stroke-width="5" stroke-linecap="round"/>
        <path d="M20 5C202 -101 327 -101 450 -49" fill="none" stroke="#c1df93" stroke-width="7" stroke-opacity=".28"/>
    </g>'''


def egg(x, y, radius=65):
    ribs = "".join(f'<path d="M{x} {y-radius}Q{x+offset} {y+5} {x} {y+radius*.84}"/>'
                   for offset in (-50, -30, -10, 10, 30, 50))
    return f'''<g class="egg">
      <ellipse cx="{x}" cy="{y}" rx="{radius*.63}" ry="{radius}" fill="#f3edc8" stroke="#67785c" stroke-width="6"/>
      <g fill="none" stroke="#adad82" stroke-width="3" opacity=".8">{ribs}</g>
      <ellipse cx="{x-13}" cy="{y-27}" rx="7" ry="15" fill="#faf7e3" opacity=".82"/>
    </g>'''


def caterpillar(x, y, scale=1):
    body = []
    for i in range(10):
        cx, cy = i * 36, -14 * math.sin(i / 2.2)
        r = 28 + i * .58
        body.append(f'''<ellipse cx="{cx}" cy="{cy}" rx="29" ry="{r}" fill="#f1dfa0" stroke="#213738" stroke-width="7"/>
        <path d="M{cx+5} {cy-r+3}q21 {r:.1f} -1 {r*2-6:.1f}" fill="none" stroke="#232e31" stroke-width="10"/>
        <path d="M{cx-16} {cy-r+9}q13 {r-7:.1f} 0 {r*2-18:.1f}" fill="none" stroke="#e9b64d" stroke-width="5"/>''')
    return f'''<g transform="translate({x} {y}) scale({scale})"><g class="caterpillar">
      <path d="M3 19l-15 24m33-21 4 25m63-26 4 25m69-22 4 20m52-22 10 20m53-18 17 20"
            fill="none" stroke="#293733" stroke-width="10" stroke-linecap="round"/>
      {"".join(body)}
      <path d="M326-26q4-35 22-48m-21 48q21-29 40-30M-10-25q-14-19-24-25" stroke="#243334" stroke-width="6" fill="none" stroke-linecap="round"/>
      <circle cx="338" cy="-6" r="5" fill="#293437"/>
    </g></g>'''


def chrysalis(x, y, *, shell=False):
    fill = "#8b9279" if shell else "#80af72"
    opacity = ".48" if shell else "1"
    return f'''<g transform="translate({x} {y})"><g class="chrysalis" opacity="{opacity}">
      <path d="M0-110v31" stroke="#e3dac2" stroke-width="7" stroke-linecap="round"/>
      <path d="M0-87C-23-61-65-43-70 27C-67 116-21 158 0 159C43 142 67 86 67 15C64-41 25-71 0-87Z"
            fill="{fill}" stroke="#314c44" stroke-width="7"/>
      <path d="M-19-53q-45 38-42 85q12 83 48 104M16-62q49 40 39 104" fill="none" stroke="#c8dd95" stroke-width="7" opacity=".68"/>
      <path d="M-59-5Q0 21 59-4" fill="none" stroke="#31594e" stroke-width="7"/>
      {"".join(f'<circle cx="{i*17}" cy="{10-abs(i)*2}" r="4.5" fill="#ffe2a0"/>' for i in range(-3,4))}
      {f'<path d="M5-67L-12 8L11 47L-16 101" fill="none" stroke="#293735" stroke-width="7"/>' if shell else ''}
    </g></g>'''


def adult(x, y, scale=1, silhouette=False):
    orange, inner = ("#6e594b", "#99765f") if silhouette else ("#ec8a36", "#f7ab4d")
    edge = "#2d282a"
    wing = f'''<g class="wing">
      <path d="M4 13C86-138 251-187 285-150C321-119 267-9 186 45C215 132 122 163 66 109C26 80 20 50 4 13Z" fill="{orange}" stroke="{edge}" stroke-width="20"/>
      <path d="M41 23C97-71 208-121 249-129C236-62 209-15 164 30C164 85 115 131 68 90C51 68 43 50 41 23Z" fill="{inner}"/>
      <path d="M13 18L246-148M21 25L266-78M24 33L213 2M29 40L189 46M30 50L155 100M39 62L102 123M66-37l99 20m-58-63 95 20m-49-54 57 13"
            fill="none" stroke="{edge}" stroke-width="6" stroke-linecap="round"/>
      <g fill="#f7e6bf"><circle cx="266" cy="-143" r="6"/><circle cx="288" cy="-117" r="6"/><circle cx="280" cy="-91" r="6"/>
        <circle cx="268" cy="-65" r="6"/><circle cx="250" cy="-33" r="6"/><circle cx="227" cy="-9" r="5"/>
        <circle cx="200" cy="18" r="5"/><circle cx="194" cy="73" r="5"/><circle cx="181" cy="97" r="5"/>
        <circle cx="158" cy="119" r="6"/><circle cx="130" cy="129" r="5"/><circle cx="106" cy="124" r="5"/></g>
    </g>'''
    return f'''<g transform="translate({x} {y}) scale({scale})"><g class="butterfly">
      {wing}<g transform="scale(-1 1)">{wing}</g>
      <path d="M0-17q-17-2-14 40q3 82 14 95q11-13 14-95q3-42-14-40Z" fill="{edge}"/>
      <path d="M-5-17q-8-34-31-43M5-17q8-34 31-43" stroke="{edge}" stroke-width="6" fill="none" stroke-linecap="round"/>
    </g></g>'''


def flowers(x, y, count):
    stems = []
    for i in range(count):
        cx, cy = x + i * 73, y + (i*37 % 98)
        petals = "".join(f'<ellipse cx="{cx}" cy="{cy-18}" rx="9" ry="17" transform="rotate({turn*60} {cx} {cy})"/>'
                         for turn in range(6))
        stems.append(f'''<path d="M{cx-45} 1390Q{cx+35} 1177 {cx} {cy}"
            stroke="#42694e" stroke-width="7" fill="none"/>
            <g fill="{["#d687a0", "#dba877", "#d7a4be"][i%3]}">{petals}</g>
            <circle cx="{cx}" cy="{cy}" r="10" fill="#e2bc73"/>''')
    return "".join(stems)


def monarch_frame(stage, scene_id, elapsed, duration):
    label, upper, lower = STAGES[stage]
    key = scene_id[1:]
    glow_points = "".join(f'<circle cx="{(i*131+40)%1080}" cy="{280+(i*149)%920}" r="{4+(i*9)%21}" opacity="{.08+(i%4)*.03}"/>'
                          for i in range(33))
    plant = f'''<path d="M145 1450Q220 1040 415 765Q497 651 552 545" fill="none" stroke="#345f47" stroke-width="20"/>
      {leaf(235,1110,.86,153,"#416d50")}{leaf(395,800,.97,-31)}{leaf(322,1040,1.14,-7,"#659653")}{leaf(479,688,.60,-107,"#73975b")}'''
    twig = '<path d="M-50 638Q347 530 835 638L1100 571" fill="none" stroke="#665848" stroke-linecap="round" stroke-width="36"/>'
    branch = f'{twig}{leaf(800,607,.55,-30,"#6e9262")}{leaf(215,590,.52,-155,"#56805f")}'
    subjects = {
        "egg": plant + egg(630, 975),
        "hatch": plant + egg(583, 980, 46) + caterpillar(609, 1000, .48),
        "larva": plant + caterpillar(391, 883, 1.24),
        "chrysalis": branch + chrysalis(548, 735),
        "emerge": branch + chrysalis(535, 737, shell=True) + adult(536, 950, .62),
        "adult": flowers(155, 1030, 11) + adult(525, 788, 1.03),
        "lay": plant + adult(515, 812, .76) + egg(650, 989, 32),
        "death": flowers(330, 1070, 6) + adult(530, 1072, .53, silhouette=True) + leaf(600,930,.7,-32) + egg(756, 889, 26),
    }
    art = f'''<svg class="stage" viewBox="0 0 1080 1920" aria-hidden="true">
      <defs>
        <linearGradient id="{key}-air" x2="0" y2="100%"><stop stop-color="{upper}"/><stop offset="1" stop-color="{lower}"/></linearGradient>
        <radialGradient id="{key}-sun"><stop stop-color="#ffe4a3" stop-opacity=".50"/><stop offset="1" stop-color="#ffe4a3" stop-opacity="0"/></radialGradient>
      </defs>
      <rect width="1080" height="1920" fill="url(#{key}-air)"/>
      <circle cx="794" cy="564" r="507" fill="url(#{key}-sun)"/>
      <g fill="#fcdeb1">{glow_points}</g>
      <path d="M-20 1420Q152 1045 342 1335T652 1342T1100 1210V1920H-20Z" fill="#254e47" opacity=".45"/>
      <path d="M-20 1610Q204 1260 476 1480T1100 1480V1920H-20Z" fill="#152f36" opacity=".75"/>
      <g class="specimen">{subjects[stage]}</g>
      <text x="84" y="185" fill="#fff1d2" font-family="DejaVu Sans" font-size="32"
            letter-spacing="8" font-weight="700">MONARCH  /  LIFE CYCLE</text>
      <path d="M84 223h138" stroke="#f8cb79" stroke-width="4"/>
      <text x="84" y="327" fill="#fff1d2" font-family="DejaVu Serif" font-size="66" font-weight="700">{html.escape(label)}</text>
      {f'<text x="88" y="402" fill="#f8dbac" font-family="DejaVu Serif" font-size="38" font-style="italic">Danaus plexippus</text>' if stage == "egg" else ""}
    </svg>'''
    drift = f'tl.fromTo("{scene_id} .specimen", {{y:9}}, {{y:-14,duration:{duration:.5f},ease:"sine.inOut"}}, {elapsed});'
    commands = [drift]
    if stage in ("adult", "lay", "emerge"):
        beat = .38 if stage == "adult" else .85
        repetitions = max(0, int(duration / beat) - 1)
        commands.append(f'tl.fromTo("{scene_id} .wing", {{scaleX:.33,transformOrigin:"0% 57%"}},'
                        f'{{scaleX:1,duration:{beat},repeat:{repetitions},yoyo:true,ease:"sine.inOut"}}, {elapsed});')
    if stage in ("larva", "hatch"):
        commands.append(f'tl.to("{scene_id} .caterpillar", {{x:{105 if stage=="larva" else 60},'
                        f'duration:{duration:.5f},ease:"sine.inOut"}}, {elapsed});')
    if stage == "death":
        commands.append(f'tl.to("{scene_id} .butterfly", {{rotation:10,opacity:.46,duration:2.4}}, {elapsed});')
    return art, commands
