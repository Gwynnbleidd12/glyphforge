#version 330 core

uniform sampler2D u_image;
uniform sampler2D u_glow;
uniform float u_amount;

out vec4 color;

void main() {
    vec2 uv = gl_FragCoord.xy / vec2(textureSize(u_image, 0));
    vec3 base = texture(u_image, uv).rgb;
    vec3 glow = texture(u_glow, uv).rgb * u_amount * 2.0;
    color = vec4(base + glow * (1.0 - base), 1.0);   // screen-like: never clips hard
}
