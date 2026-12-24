#version 330 core

uniform sampler2D u_image;
uniform vec2 u_corner;   // bottom-left pixel of the area on the target
uniform vec2 u_area;     // its size in pixels

out vec4 color;

void main() {
    // Four soft samples per pixel, so that thin strokes survive being made smaller.
    vec2 uv = (gl_FragCoord.xy - u_corner) / u_area;
    vec2 d = 0.25 / u_area;
    color = 0.25 * (texture(u_image, uv + vec2(d.x, d.y)) + texture(u_image, uv + vec2(-d.x, d.y))
                  + texture(u_image, uv + vec2(d.x, -d.y)) + texture(u_image, uv - d));
}
