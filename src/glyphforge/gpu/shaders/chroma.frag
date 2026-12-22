#version 330 core

uniform sampler2D u_image;
uniform float u_shift;        // in texture coordinates

out vec4 color;

void main() {
    vec2 uv = gl_FragCoord.xy / vec2(textureSize(u_image, 0));
    vec2 d = vec2(u_shift, 0.0);
    color = vec4(texture(u_image, uv + d).r, texture(u_image, uv).g, texture(u_image, uv - d).b, 1.0);
}
