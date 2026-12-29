// Single letters at free places: flowers, bats, stars.
uniform int u_marks[16];
uniform vec2 u_letter;   // size of a letter in the sheet
in vec2 q;
in vec4 i;
out vec2 at;
out vec3 col;
flat out int glyph;

void main() {
    gl_Position = vec4(9, 9, 9, 1);
    vec3 p;
    int mark;
    float size;
    sprite(i, p, mark, col, size);
    vec3 s = project(p);
    if (size <= 0. || s.z < 1.6) return;
    float h = size * u_size.y / 900.;
    glyph = u_marks[mark];
    at = vec2(q.x + .5, 1. - q.y);
    s.xy += (q - vec2(0, .5)) * vec2(h * u_letter.x / u_letter.y, h) * 2. / u_size;
    gl_Position = vec4(s.xy, depth_of(length(p - u_eye) - .3), 1);
}
