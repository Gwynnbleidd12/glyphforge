#version 330 core

// The hand, for pictures without a system cursor: an arrow and a ring after a press.
uniform float u_height;  // of the target, in pixels
uniform vec3 u_arrow;    // tip x, y (y down) and size in pixels; size 0 = hidden
uniform vec4 u_ring;     // center x, y, radius, strength
uniform float u_line;    // thickness of the ring

out vec4 color;

const int N = 7;
const vec2 SHAPE[N] = vec2[N](
    vec2(0.0, 0.0), vec2(0.0, 0.84), vec2(0.19, 0.66), vec2(0.32, 0.96),
    vec2(0.45, 0.905), vec2(0.32, 0.61), vec2(0.58, 0.59));

float arrow(vec2 p) {  // distance to the outline, negative inside
    float d = dot(p - SHAPE[0], p - SHAPE[0]);
    float s = 1.0;
    for (int i = 0, j = N - 1; i < N; j = i, i++) {
        vec2 e = SHAPE[j] - SHAPE[i];
        vec2 w = p - SHAPE[i];
        vec2 b = w - e * clamp(dot(w, e) / dot(e, e), 0.0, 1.0);
        d = min(d, dot(b, b));
        bvec3 c = bvec3(p.y >= SHAPE[i].y, p.y < SHAPE[j].y, e.x * w.y > e.y * w.x);
        if (all(c) || all(not(c))) s = -s;
    }
    return s * sqrt(d);
}

void main() {
    vec2 p = vec2(gl_FragCoord.x, u_height - gl_FragCoord.y);
    float ring = abs(length(p - u_ring.xy) - u_ring.z) - 0.5 * u_line;
    color = vec4(vec3(1.0), u_ring.w * clamp(0.5 - ring, 0.0, 1.0));
    if (u_arrow.z > 0.0) {
        float d = arrow((p - u_arrow.xy) / u_arrow.z) * u_arrow.z;
        float edge = clamp(0.5 + 0.07 * u_arrow.z - d, 0.0, 1.0);  // dark outline around it
        float fill = clamp(0.5 - d, 0.0, 1.0);
        color = mix(color, vec4(vec3(0.96 * fill), 1.0), edge);
    }
}
