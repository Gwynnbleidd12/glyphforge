// Colors of everything solid, and the sky.
uniform vec3 u_moon;   // direction
const vec3 MOONLIGHT = vec3(.72, .80, 1.), KEY = vec3(-.51943, .67926, .51943);

float distance_to(vec3 p, bool own) { return own ? figure(p).x : world(p).x; }

vec3 normal_at(vec3 p, bool own) {
    vec2 e = vec2(1, -1) * (own ? .010 : .022);
    return normalize(e.xyy * distance_to(p + e.xyy, own) + e.yyx * distance_to(p + e.yyx, own)
        + e.yxy * distance_to(p + e.yxy, own) + e.xxx * distance_to(p + e.xxx, own));
}
float shade(vec3 p, vec3 rd, float id, out vec3 col, out float material) {
    bool own = id > 9.;
    vec3 n = normal_at(p, own);
    float key = max(dot(n, KEY), 0.), rim = pow(1. - max(-dot(n, rd), 0.), 2.5), l = 0.;
    vec3 lv = u_lamp - p;
    float lamp = .75 / (1. + 1.5 * dot(lv, lv)) * (.35 + .65 * max(dot(n, normalize(lv)), 0.)) * (.94 + .06 * sin(u_time * 11.));
    if (id < 1.5) {
        material = 5.;
        col = vec3(.30, .40, .38);
        l = .20 + .12 * fbm(p.xz * 3.);
    } else if (id < 3.) {
        material = 0.;
        l = .16 + .80 * key + .10 * rim;
        if (id < 2.2) {
            if (burning(p)) {
                col = vec3(1., .30, .16);
                return .80 + .2 * sin(u_time * 3. + p.x * 3.) * noise(vec2(u_time * 1.5, p.x));
            }
            col = vec3(.66, .66, .78);
            vec2 b = vec2(p.x + p.z * .3, p.y);
            float row = floor(b.y * 3.2), x = b.x * 1.7 + .5 * mod(row, 2.);
            float joint = max(step(.43, abs(fract(b.y * 3.2) - .5)), step(.455, abs(fract(x) - .5)));
            l *= mix(.78 + .4 * hash1(vec2(floor(x), row)), .32, joint);
        } else {
            col = vec3(.74, .66, .68);
            l *= .75 + .5 * fbm(p.xz * 4. + p.y * 4.);
        }
        float moss = smoothstep(.52, .72, fbm(p.xz * 1.8 + p.y)) * step(p.y, 2.2);
        col = mix(col, vec3(.36, .62, .46), moss * .8);
    } else if (id < 3.5) {
        material = 2.;
        col = vec3(.62, .46, .56);
        l = .22 + .6 * key + .15 * rim;
    } else if (id < 4.5) {
        material = 1.;
        bool orange = length(p.xz - TREE.xz) < 2.6 && p.y > 1.6;
        col = orange ? mix(vec3(.66, .22, .16), vec3(.95, .50, .22), key * .8 + .3 * noise(p.xy * 3.))
            : length(p.xz - BUSH.xz) < 1.2 ? mix(vec3(.24, .52, .44), vec3(.42, .72, .50), key) : vec3(.24, .44, .46);
        l = (.16 + .66 * key + .12 * rim) * (.6 + .75 * noise(p.xy * 7. + p.z * 5.));
    } else if (id < 5.5) {
        material = 4.;
        col = vec3(.50, .74, .66);
        l = .24 + .58 * key + .45 * rim;
    } else if (id < 6.5) {
        material = 4.;
        col = vec3(1., .86, .30);
        return 1.;
    } else {
        material = 3.;
        if (id < 10.5) {
            col = vec3(.76, .07, .15);
            l = .22 + .74 * key + .50 * rim;
        } else if (id < 11.5) {
            col = mix(vec3(.50, .52, .66), vec3(.92, .94, 1.), key);
            l = .20 + .55 * key + .55 * rim + .7 * pow(max(dot(n, normalize(KEY - rd)), 0.), 26.);
        } else if (id < 12.5) {
            col = vec3(.95, .10, .14);
            l = .14 + .50 * key + .25 * rim;
        } else if (id < 13.5) {
            col = vec3(1., .16, .14);
            return 1.;
        } else if (id < 14.5) {   // a line of characters burns in the blade
            vec3 q = figure_space(p) - HAND;
            float u = dot(q, BLADE), off = abs(dot(q, normalize(cross(BLADE, vec3(0, 0, 1)))));
            col = vec3(.80, .87, 1.);
            l = .50 + .45 * key + .35 * rim;
            if (off < .019 && u < 1.28 && fract(u * 5.2) > .34) { col = vec3(1., .14, .13); l = 1.; }
        } else {
            col = vec3(.95, .70, .32);
            l = .45 + .6 * key + .3 * rim;
        }
    }
    l += (own ? .20 : .07) * (1. - key) * max(-dot(n, rd), 0.);   // so that nothing gets lost in the dark
    vec3 lit = own ? col * vec3(1.1, .8, .6) : RED * (.5 + col * .7);
    col = mix(col * mix(vec3(1), MOONLIGHT, .35), lit, clamp(lamp * 1.1, 0., .75));
    return clamp(l * .86 + lamp * (own ? .22 : .8), 0., 1.);
}
float sky(vec3 rd, bool mirrored, out vec3 col, out float material) {
    float m = dot(rd, u_moon);
    material = 0.;
    col = vec3(.93, .95, 1.);
    if (m > .9958) {
        vec3 a = normalize(cross(u_moon, vec3(0, 1, 0))), b = cross(a, u_moon);
        return .98 - .42 * smoothstep(.42, .72, fbm(vec2(dot(rd, a), dot(rd, b)) * 33. + 5.));
    }
    if (mirrored) return .45 * smoothstep(.988, .9958, m);
    material = 5.;   // a red line where the day will come
    col = vec3(.80, .16, .20);
    return .34 * exp(-abs(rd.y + .055 + .02 * noise(rd.xz * 9.)) * 16.);
}
