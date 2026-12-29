#version 330
uniform vec2 u_size, u_letter;
in vec2 q;
in vec4 i;       // top left corner in pixels, glyph, strength
in vec3 tint;
out vec2 at;
out vec4 col;
flat out int glyph;
void main() {
    at = vec2(q.x + .5, 1. - q.y);
    glyph = int(i.z + .5);
    col = vec4(tint, i.w);
    vec2 pixel = i.xy + at * u_letter;
    gl_Position = vec4(pixel.x / u_size.x * 2. - 1., 1. - pixel.y / u_size.y * 2., 0, 1);
}
