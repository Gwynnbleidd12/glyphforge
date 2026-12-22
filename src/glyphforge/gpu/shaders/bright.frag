#version 330 core

// Shrinks to a quarter and keeps only what is bright enough to glow.
uniform sampler2D u_image;
uniform vec2 u_target;
uniform float u_threshold;

out vec4 color;

void main() {
    vec2 uv = gl_FragCoord.xy / u_target;
    vec2 d = 1.0 / vec2(textureSize(u_image, 0));
    vec3 c = texture(u_image, uv + d * vec2(-1.0, -1.0)).rgb + texture(u_image, uv + d * vec2(1.0, -1.0)).rgb
           + texture(u_image, uv + d * vec2(-1.0, 1.0)).rgb + texture(u_image, uv + d).rgb;
    c *= 0.25;
    float level = max(c.r, max(c.g, c.b));
    color = vec4(c * smoothstep(u_threshold * 0.5, u_threshold * 1.5, level), 1.0);
}
