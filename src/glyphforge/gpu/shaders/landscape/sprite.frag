#version 330
uniform sampler2D u_sheet;
uniform vec2 u_letter;
in vec2 at;
in vec3 col;
flat in int glyph;
out vec4 color;
void main() {
    vec2 corner = vec2(glyph % 16, glyph / 16) * u_letter;
    vec2 inside = clamp(at * u_letter, vec2(.5), u_letter - .5);
    float k = textureLod(u_sheet, (corner + inside) / vec2(textureSize(u_sheet, 0)), 0.).r;
    if (k < .35) discard;
    color = vec4(col * k, 1);
}
