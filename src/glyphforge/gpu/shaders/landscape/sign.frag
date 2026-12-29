#version 330
uniform sampler2D u_sheet;
uniform vec2 u_letter;
in vec2 at;
in vec4 col;
flat in int glyph;
out vec4 color;
void main() {
    ivec2 size = ivec2(u_letter + .5);
    ivec2 texel = ivec2(glyph % 16, glyph / 16) * size + ivec2(clamp(at * u_letter, vec2(0), u_letter - .5));
    color = vec4(col.rgb, col.a * texelFetch(u_sheet, texel, 0).r);
}
