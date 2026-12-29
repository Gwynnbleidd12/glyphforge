// The knight: 10 cape, 11 armor, 12 lining, 13 red glow, 14 blade, 15 gold.
// Only `figure` knows him. `world`, and with it the mirror, never does.
uniform vec3 u_knight;          // where he stands
uniform float u_turn;
uniform vec3 u_feet[2], u_knees[2];   // left and right, as he sees them
uniform float u_hips, u_lean, u_swing, u_pace;
uniform vec2 u_cape;            // where the hem is blown to

const float TALL = 1.3;
const vec3 HAND = vec3(.60, .98, .34), BLADE = vec3(.61211, .78982, .01975);

vec3 legs_space(vec3 w) {
    vec3 p = (w - u_knight) / TALL;
    float c = cos(u_turn), s = sin(u_turn);
    p.xz = mat2(c, -s, s, c) * p.xz;
    return p;
}
vec3 figure_space(vec3 w) {
    vec3 p = legs_space(w);
    p.y += u_hips;
    p.z -= u_lean * max(p.y - .7, 0.);
    return p;
}
vec2 figure(vec3 w) {
    vec3 f = legs_space(w), p = figure_space(w);
    vec3 a = vec3(abs(p.x), p.yz);
    float breath = .010 * sin(u_time * 1.5), b = 1e3;
    for (int i = 0; i < 2; i++) {
        vec3 hip = vec3(i == 0 ? -.10 : .10, .78 - u_hips, 0), knee = u_knees[i], foot = u_feet[i];
        b = min(b, capsule(f, hip, knee, .095, .075));
        b = min(b, capsule(f, knee, foot, .075, .062));
        b = min(b, ellipsoid(f - foot - vec3(0, -.015, .07), vec3(.065, .05, .14)));
        b = min(b, ellipsoid(f - knee - vec3(0, .01, .04), vec3(.075, .085, .06)));
    }
    b = min(b, capsule(p, vec3(0, .78, 0), vec3(0, 1.14 + breath, .01), .125, .20));
    b = min(b, box(p - vec3(0, .70, 0), vec3(.17 - .35 * (p.y - .7), .10, .12)) - .02);
    // shoulders with one swept spike each
    b = min(b, ellipsoid(a - vec3(.29, 1.17 + breath, 0), vec3(.155, .095, .14)));
    b = min(b, ellipsoid(a - vec3(.335, 1.08 + breath, 0), vec3(.13, .07, .12)));
    b = min(b, capsule(a, vec3(.36, 1.22 + breath, -.02), vec3(.56, 1.42 + breath, -.06), .045, .004));
    // helm
    b = min(b, capsule(p, vec3(0, 1.42 + breath, 0), vec3(0, 1.56 + breath, -.015), .105, .115));
    b = min(b, capsule(p, vec3(0, 1.36 + breath, .10), vec3(0, 1.50 + breath, .115), .012, .03));
    // broken crown
    float gold = 1e3;
    if (p.y > 1.4) for (int i = 0; i < 6; i++) {
        float an = -1.9 + .76 * float(i), h = i == 4 ? .05 : (i == 2 || i == 3 ? .20 : .14);
        vec3 k = vec3(sin(an) * .115, 1.63 + breath, cos(an) * .115 - .015);
        gold = min(gold, capsule(p, k, k + vec3(sin(an) * .03, h, cos(an) * .03), .020, .004));
    }
    // sword arm, and the other one, which swings
    vec3 shoulder = vec3(.31, 1.06 + breath, .03), elbow = vec3(.49, .86, .12);
    b = min(b, capsule(p, shoulder, elbow, .07, .06));
    b = min(b, capsule(p, elbow, HAND, .06, .05));
    vec3 free_elbow = vec3(-.44, .88, -.02 + .10 * u_swing), free_hand = vec3(-.46, .68, .10 + .30 * u_swing);
    b = min(b, capsule(p, vec3(-.31, 1.06 + breath, .03), free_elbow, .07, .055));
    b = min(b, capsule(p, free_elbow, free_hand, .055, .045));
    vec2 d = nearer(vec2(b, 11.), vec2(gold, 15.));
    d = nearer(d, vec2(box(p - vec3(0, 1.505 + breath, .115), vec3(.078, .012, .03)), 13.));
    d = nearer(d, vec2(length(p - vec3(0, 1.12 + breath, .195)) - .032, 13.));
    // sword
    vec3 q = p - HAND, sd = normalize(cross(BLADE, vec3(0, 0, 1)));
    float u = dot(q, BLADE);
    vec2 cs = vec2(dot(q, sd), q.z - BLADE.z * u);
    float edge = abs(cs.x) * .93 + abs(cs.y) * 2.2 - .062 * (1. - smoothstep(1.15, 1.52, u));
    d = nearer(d, vec2(max(edge, max(.12 - u, u - 1.52)) * .45, 14.));
    float guard = capsule(p, HAND + BLADE * .15 - sd * .17, HAND + BLADE * .15 + sd * .17, .022, .022);
    d = nearer(d, vec2(min(guard, capsule(p, HAND - BLADE * .16, HAND + BLADE * .1, .022, .022)), 15.));
    d = nearer(d, vec2(length(q + BLADE * .18) - .035, 13.));
    // cape: high split collar, long torn tail
    float low = clamp((1.2 - p.y) / 1.2, 0., 1.1);
    vec3 k = p;
    k.xz -= u_cape * pow(low, 1.4) * (1. + .22 * sin(u_time * 1.7 + p.y * 3.));
    k.x -= (.03 + .05 * u_pace) * low * sin(u_time * (2.1 + 3. * u_pace) + p.y * 5.);
    float at = atan(k.x, -k.z), wide = .20 + .30 * pow(low, 1.2);
    float fold = .030 * sin(at * 8. + p.y * 2.5 + u_time * .8) * smoothstep(1.2, .6, p.y);
    float round_ = length(k.xz * vec2(.92, 1.1) + vec2(0, .02));
    float torn = .03 + .16 * abs(sin(at * 5.3 + 1.)) * abs(sin(at * 2.1));
    float cape = max(max(abs(round_ - wide - fold) - .014, max(p.y - 1.22 - breath, torn - p.y)), k.z - .02 + .10 * (1.2 - p.y)) * .55;
    float collar = max(max(abs(length(p.xz * vec2(.9, 1.)) - .15 - .42 * (p.y - 1.2)) - .013, max(1.18 - p.y, p.y - 1.50 + .5 * max(p.z + .12, 0.))), p.z - .02) * .7;
    d = nearer(d, vec2(min(cape, collar), round_ < wide + fold ? 12. : 10.));
    d.x *= TALL;
    return d;
}
