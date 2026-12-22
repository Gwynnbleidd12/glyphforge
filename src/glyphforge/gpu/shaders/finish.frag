#version 330 core

// Scanlines, grain and vignette only need the pixel itself, so they share one pass.
uniform sampler2D u_image;
uniform float u_scan;
uniform float u_scan_period;  // pixels
uniform float u_grain;
uniform float u_tick;
uniform float u_vignette;
uniform float u_vignette_size;

out vec4 color;

float hash(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.zyx + 31.32);
    return fract((p.x + p.y) * p.z);
}

void main() {
    vec2 size = vec2(textureSize(u_image, 0));
    vec2 uv = gl_FragCoord.xy / size;
    vec3 c = texture(u_image, uv).rgb;
    float wave = 0.5 + 0.5 * cos(6.2831853 * (size.y - gl_FragCoord.y) / u_scan_period);
    c *= 1.0 - 0.6 * u_scan * wave;
    c += (hash(vec3(gl_FragCoord.xy, u_tick)) - 0.5) * 0.35 * u_grain;
    float corner = length((uv - 0.5) * 2.0) / 1.41421356;
    c *= 1.0 - u_vignette * smoothstep(u_vignette_size * 0.6, 1.1, corner);
    color = vec4(clamp(c, 0.0, 1.0), 1.0);
}
