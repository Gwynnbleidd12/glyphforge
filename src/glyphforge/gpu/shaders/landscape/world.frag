// One pixel per cell of the world.
// A = color, brightness    B = material (+10 on water), mark or -1, depth, choice of letter
uniform int u_mirror;
layout(location = 0) out vec4 A;
layout(location = 1) out vec4 B;
const float FAR = 45.;

void main() {
    vec3 rd = ray(u_origin + gl_FragCoord.xy * u_cell);
    vec3 col = vec3(0);
    float material = 0., l = 0., mark = -1.;
    float tw = rd.y < -1e-4 ? (u_water - u_eye.y) / rd.y : 1e3;
    vec2 h = march_world(u_eye, rd, .3, min(tw, FAR), 130);
    float t = h.x;
    if (h.y > 0.) {
        vec3 p = u_eye + rd * t;
        l = shade(p, rd, h.y, col, material);
        B = vec4(material, -1., t, letter_at(place_of(p, material), t));
    } else if (tw < FAR) {   // water: a mirror first, then its own marks
        t = tw;
        vec3 p = u_eye + rd * t;
        float pinned = letter_at(p.xz, t);
        float d = ripple(p.xz);
        vec2 g = vec2(ripple(p.xz + vec2(.05, 0)) - d, ripple(p.xz + vec2(0, .05)) - d) / .05;
        vec2 wave = .030 * vec2(sin(p.z * 7. + u_time * 1.9 + p.x * 1.3), cos(p.x * 5. - u_time * 1.3));
        material = 6.;
        l = .17 + .20 * fbm(p.xz * vec2(.9, 2.6) + vec2(u_time * .12, 0));
        col = vec3(.34, .44, .66);
        vec2 m = vec2(0);
        if (u_mirror == 2 || (u_mirror == 1 && pinned > .5)) {
            vec3 r = normalize(vec3(rd.x + wave.x - .012 * g.x, -rd.y, rd.z + wave.y * .5 - .012 * g.y));
            m = march_world(p, r, .05, 26., 90);
            if (m.y > 1.6) {
                float seen;
                l = shade(p + r * m.x, r, m.y, col, seen) * .66;
                material = seen;
                col = mix(col, vec3(.42, .50, .78), .38);
                if (pinned < .30) { l *= .45; material = 6.; }
            }
        }
        if (m.y < 1.6) {
            vec3 r = normalize(vec3(rd.x + wave.x * .30 - .004 * g.x, -rd.y, rd.z + wave.y * .2 - .004 * g.y));
            vec3 c;
            float seen, s = sky(r, true, c, seen);
            if (s > .5) { l = s; col = c; material = seen; } else l += s;
        }
        float s = length(g);
        if (s > 1.1 && material > 5.5 && d > .12) {   // crests become ( ) / \ ~
            vec3 G = vec3(g.x, 0, g.y);
            vec2 e = normalize(vec2(dot(G, u_right), dot(G, u_up) * 1.3) + 1e-5);
            float a = abs(e.x);
            mark = a > .90 ? (e.x > 0. ? 1. : 0.) : a > .45 ? (e.x * e.y > 0. ? 3. : 2.) : 4.;
            l = min(.30 + .18 * s, .85);
            col = vec3(.62, .74, .95);
        }
        if (ground_at(p.xz).g > -.16 && material > 5.5 && mark < 0.) {   // along the shore
            mark = noise(p.xz * 5. + u_time * .3) > .45 ? 5. : 4.;
            l = .42;
            col = vec3(.34, .56, .72);
        }
        vec3 light = glow(p);
        float a = clamp(max(light.r, max(light.g, light.b)), 0., 1.);
        col = mix(col, light / max(a, 1e-3), min(a, .6));
        l += .5 * a * step(5.5, material);
        B = vec4(material + 10., mark, t, pinned);
    } else {
        l = sky(rd, false, col, material);
        B = vec4(material, -1., 1e3, hash1(floor(vec2(atan(rd.x, rd.z), rd.y) * 90.)));
        t = 0.;
    }
    float fog = smoothstep(14., 38., t);
    A = vec4(mix(col, vec3(.30, .38, .62), .55 * fog), clamp(l * (1. - .6 * fog), 0., 1.));
}
