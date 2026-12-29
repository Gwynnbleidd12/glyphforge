#version 330
// A thin halo around bright letters, and slightly darker corners.
uniform sampler2D u_image;
uniform vec2 u_size, u_corner;
out vec4 color;
void main() {
    vec2 uv = (gl_FragCoord.xy - u_corner) / u_size;
    vec3 c = texture(u_image, uv).rgb, halo = vec3(0);
    float total = 0.;
    vec2 reach = 2.2 / 900. * vec2(u_size.y / u_size.x, 1.);
    // 25 of the 81 samples of the study; the difference is 0.4 of 255 on average.
    for (int x = -4; x <= 4; x += 2) for (int y = -4; y <= 4; y += 2) {
        float g = exp(-float(x * x + y * y) / 9.);
        vec3 s = texture(u_image, uv + vec2(x, y) * reach).rgb;
        halo += s * max(max(s.r, s.g), s.b) * g;
        total += g;
    }
    c += .55 * halo / total;
    vec2 v = uv - .5;
    color = vec4(c * (1. - .75 * dot(v, v)), 1);
}
