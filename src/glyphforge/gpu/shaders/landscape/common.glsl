// Shared by every pass of a landscape. y is up, u_water is the height of the water.
//
// A scene defines, in `look`:
//   vec3 glow(vec3 p)                 colored light that falls on the point
//   vec3 grass_color(vec2 g, float random, float gust, float free, float dist)
//   void sprite(vec4 i, out vec3 p, out int mark, out vec3 col, out float size)
// and in `shapes`:
//   vec2 world(vec3 p)                distance to the nearest thing, and its number (> 0)
//   vec2 figure(vec3 p)               the same for the one figure drawn with small letters
//   vec3 figure_space(vec3 p)         a point as the figure sees it; pins its letters
//   float shade(vec3 p, vec3 rd, float id, out vec3 col, out float material)
//   float sky(vec3 rd, bool mirrored, out vec3 col, out float material)
//                                     mirrored: above 0.5 replaces the water, below adds to it
//   float ripple(vec2 p)              height of the waves
// The mirror only ever looks at `world` and `sky`, never at `figure`.
uniform float u_time, u_fov, u_water;
uniform vec3 u_eye, u_right, u_up, u_forward;
uniform vec2 u_size;                 // of the picture in pixels
uniform sampler2D u_ground;          // height, shore, grass, free
uniform vec2 u_ground_corner, u_ground_size;

float hash1(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3. - 2. * f);
    return mix(mix(hash1(i), hash1(i + vec2(1, 0)), f.x),
               mix(hash1(i + vec2(0, 1)), hash1(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) {
    return .5 * noise(p) + .27 * noise(p * 2.1 + 7.) + .15 * noise(p * 4.3 + 3.) + .08 * noise(p * 8.7);
}
vec4 ground_at(vec2 p) {
    vec2 n = vec2(textureSize(u_ground, 0));
    vec2 k = (p - u_ground_corner) / u_ground_size;
    return textureLod(u_ground, (k * (n - 1.) + .5) / n, 0.);
}
float gust_at(vec2 p) { return fbm(p * .35 + vec2(-u_time * .55, u_time * .12)); }

// Repeats a square patch around the place in front of the camera. Every copy keeps its place
// in the world; `edge` goes to 0 where the patch ends, so nothing appears suddenly.
vec2 spread(vec2 i, float patch_size, out float edge) {
    vec2 focus = u_eye.xz + normalize(u_forward.xz + 1e-5) * patch_size * .40;
    vec2 g = (i + floor(focus / patch_size - i + .5)) * patch_size;
    vec2 e = abs(g - focus) / (.5 * patch_size);
    edge = 1. - smoothstep(.50, .98, max(e.x, e.y));
    return g;
}

// Distances to simple bodies.
float box(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.);
}
float capsule(vec3 p, vec3 a, vec3 b, float r, float s) {
    vec3 d = b - a;
    float k = clamp(dot(p - a, d) / dot(d, d), 0., 1.);
    return length(p - a - k * d) - mix(r, s, k);
}
float ellipsoid(vec3 p, vec3 r) {
    float k = length(p / r);
    return (k - 1.) * min(r.x, min(r.y, r.z));
}
float smooth_min(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.) / k;
    return min(a, b) - h * h * k * .25;
}
vec2 nearer(vec2 a, vec2 b) { return a.x < b.x ? a : b; }
