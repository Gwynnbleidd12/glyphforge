#version 330
// Cells become letters, with depth, so that grass can stand before and behind them.
uniform sampler2D u_world_a, u_world_b, u_figure_a, u_figure_b, u_sheet, u_figure_sheet;
uniform isampler2D u_letters;
uniform vec2 u_cell, u_origin, u_figure_cell, u_figure_origin;
uniform vec3 u_background;
uniform vec2 u_range;            // nearest and farthest depth
uniform int u_marks[16];
out vec4 color;

vec3 letter(sampler2D a, sampler2D b, sampler2D sheet, vec2 cell, vec2 origin, out float z, out bool hit) {
    vec2 at = (gl_FragCoord.xy - origin) / cell;
    ivec2 c = ivec2(floor(at));
    vec4 P = texelFetch(a, c, 0), Q = texelFetch(b, c, 0);
    z = Q.z;
    hit = P.a >= .012;
    if (!hit) return vec3(0);
    int level = int(clamp(P.a * 6.99, 0., 6.));
    int glyph = Q.y >= 0. ? u_marks[int(Q.y + .5)]
        : texelFetch(u_letters, ivec2(int(Q.w * 7.99), int(mod(Q.x, 10.) + .5) * 7 + level), 0).r;
    ivec2 size = ivec2(cell + .5), f = ivec2(floor(fract(at) * cell));
    ivec2 texel = ivec2(glyph % 16, glyph / 16) * size + ivec2(f.x, size.y - 1 - f.y);
    return P.rgb * (.27 + .76 * smoothstep(.05, .85, P.a)) * texelFetch(sheet, texel, 0).r;
}
void main() {
    float z, near;
    bool hit, own;
    vec3 c = letter(u_world_a, u_world_b, u_sheet, u_cell, u_origin, z, hit);
    vec3 f = letter(u_figure_a, u_figure_b, u_figure_sheet, u_figure_cell, u_figure_origin, near, own);
    if (own) { c = f; z = near - .05; }
    color = vec4(u_background + c, 1);
    gl_FragDepth = clamp((z - u_range.x) / (u_range.y - u_range.x), 0., 1.);
}
