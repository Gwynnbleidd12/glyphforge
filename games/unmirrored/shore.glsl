uniform float u_ring_speed, u_ring_life;
// The place itself. Lists of stones and trees are generated in shore.py.
float tower(vec3 p, vec3 c, float r, float h, float k) {
    vec3 q = p - c;
    float a = length(q.xz);
    float d = max(a - r + .003 * q.y, q.y - h);
    d = min(d, max(a - r * 1.22, abs(q.y - h + .18) - .22));
    float an = atan(q.x, q.z);
    d = max(d, -max(max(-(a - r * .8), h - .12 - q.y), .25 - abs(fract(an * 1.27) - .5)));
    float t = (q.y - h) / k;
    return min(d, max((a - r * 1.12 * (1. - t)) * .45, h - q.y));
}
float gate(vec3 p) {
    vec2 q = vec2(abs(p.x - .2), p.y);
    return min(max(length(q - vec2(-.55, 1.15)) - 1.35, 1.15 - q.y), max(q.x - .8, q.y - 1.16));
}
float castle(vec3 p) {   // keep, four towers, curtain wall, gate
    p -= CASTLE;
    float outside = box(p - vec3(0, 5., 0), vec3(6.6, 6.4, 2.6));
    if (outside > 1.2) return outside;
    float d = box(p - vec3(0, 1.5, .2), vec3(5.4, 1.7, .55));
    d = min(d, box(p - vec3(0, 3.3, .45), vec3(5.4, .12 + .24 * step(.5, fract(p.x * 1.15)), .3)));
    d = min(d, box(p - vec3(.5, 3.1, -1.), vec3(1.7, 3.2, 1.)));
    d = min(d, max(box(p - vec3(.5, 7.1, -1.), vec3(1.7, 1.6, 1.)), (abs(p.x - .5) + p.y - 7.9) * .7));
    d = min(d, tower(p, vec3(-5.2, 0, .2), .95, 4.7, 2.3));
    d = min(d, tower(p, vec3(5.2, 0, .2), 1.05, 4.1, 2.0));
    d = min(d, tower(p, vec3(-1.7, 0, -.9), .72, 7.4, 2.7));
    d = min(d, tower(p, vec3(2.9, 0, -1.), .60, 8.6, 2.9));
    return max(d, -max(gate(p), abs(p.z - 1.) - .9));
}
bool burning(vec3 p) {   // windows and gate
    p -= CASTLE;
    if (gate(p) < 0. && p.z < .62) return true;
    vec2 w = vec2(abs(p.x - .5) - .62, p.y - 5.2);
    if (max(abs(w.x) - .17, abs(w.y) - .62) < 0. && p.z > -.6) return true;
    if (length(vec2(p.x - .5, p.y - 7.1)) < .42) return true;
    return max(abs(p.x + 1.7) - .13, abs(p.y - 6.1) - .36) < 0.
        || max(abs(p.x - 2.9) - .12, abs(p.y - 7.2) - .36) < 0.
        || max(abs(p.x + 5.2) - .14, abs(p.y - 3.5) - .34) < 0.
        || max(abs(p.x - 5.2) - .14, abs(p.y - 2.8) - .34) < 0.;
}
float trunk(vec3 p) {
    vec3 q = p - TREE;
    float d = capsule(q, vec3(0), vec3(.18, 1.3, 0), .26, .17);
    d = min(d, capsule(q, vec3(.18, 1.3, 0), vec3(-.35, 2.5, .1), .16, .09));
    d = min(d, capsule(q, vec3(.18, 1.3, 0), vec3(.95, 2.35, -.1), .13, .06));
    return min(d, capsule(q, vec3(-.35, 2.5, .1), vec3(-1.05, 3.0, .1), .08, .03));
}
float leaves(vec3 p) {
    float d = 1e3;
    vec3 q = p - TREE;
    q.x += .03 * sin(u_time * 1.3 + q.y);
    float ball = length(q - vec3(0, 3.1, 0)) - 2.;
    if (ball < .6) {
        d = length(q - vec3(-.55, 3., .1)) - .85;
        d = smooth_min(d, length(q - vec3(.75, 2.85, -.1)) - .8, .4);
        d = smooth_min(d, length(q - vec3(.05, 3.55, 0)) - .75, .4);
    } else d = ball;
    for (int i = 0; i < PINES.length(); i++) {
        vec3 r = p - vec3(PINES[i].x, 0, PINES[i].y);
        r.x += .02 * sin(u_time + float(i) + r.y);
        float k = fract(r.y * 1.25);
        d = min(d, max((length(r.xz) - (.95 - .27 * r.y) * (1.07 - .45 * k)) * .55, max(r.y - 3.4, .35 - r.y)));
    }
    d = min(d, ellipsoid(p - BUSH, BUSH_SIZE));
    return d > 1. ? d - .12 : d - .20 * (noise(p.xy * 3.6 + p.z * 2.) - .4);
}
vec2 drowned(vec3 p) {   // stands in the lake and sways, half under water
    p -= vec3(DROWNED.x + .06 * sin(u_time * .9), -.55 + .03 * sin(u_time * 1.7), DROWNED.y);
    float outside = length(p - vec3(0, 1., .2)) - 1.7;
    if (outside > .5) return vec2(outside, 5.);
    float c = cos(1.15), s = sin(1.15), a = .10 * sin(u_time * 1.6);
    p.xz = mat2(c, -s, s, c) * p.xz;
    float d = capsule(p, vec3(0, .2, 0), vec3(0, 1.15, .14), .22, .30);
    d = smooth_min(d, ellipsoid(p - vec3(0, 1.62, .34), vec3(.19, .23, .22)), .12);
    vec3 q = vec3(abs(p.x), p.yz);
    d = smooth_min(d, capsule(q, vec3(.32, 1.28, .12), vec3(.66, .92, .36 + a), .10, .075), .08);
    d = min(d, capsule(q, vec3(.66, .92, .36 + a), vec3(.54, .68, .92 + a), .07, .05));
    d = min(d, capsule(q, vec3(.54, .68, .92 + a), vec3(.50, .60, 1.16 + a), .05, .012));
    d = min(d, capsule(q, vec3(.5, .7, .9 + a), vec3(.40, .64, 1.13 + a), .035, .01));
    d = min(d, capsule(p, vec3(0, 1.3, -.16), vec3(0, .6, -.24), .10, .05)) + .012 * sin(p.y * 40.);
    float eyes = length(q - vec3(.075, 1.66, .53)) - .042;
    return eyes < d ? vec2(eyes, 6.) : vec2(d, 5.);
}
// 1 ground, 2 castle, 2.5 stones, 3 wood, 4 leaves, 5 the drowned, 6 its eyes
vec2 world(vec3 p) {
    vec2 d = vec2(p.y > .7 ? p.y - .3 : (p.y - ground_at(p.xz).r) * .75, 1.);
    d = nearer(d, vec2(castle(p), 2.));
    d = nearer(d, vec2(stones(p), 2.5));
    d = nearer(d, vec2(trunk(p), 3.));
    d = nearer(d, vec2(leaves(p) * .8, 4.));
    return nearer(d, drowned(p));
}
float ripple(vec2 p) {
    float q = length(p - DROWNED), h = .8 * sin(q * 6. - u_time * 3.6) * exp(-q * .6);
    for (int i = 0; i < 16; i++) {
        vec4 ring = u_rings[i];
        if (ring.w <= 0.) continue;
        float r = length(p - ring.xy), front = r - u_ring_speed * ring.z;
        h += ring.w * sin(front * 5.236) * exp(-1.6 * front * front - ring.z / u_ring_life) * smoothstep(.1, .5, r);
    }
    return h;
}
