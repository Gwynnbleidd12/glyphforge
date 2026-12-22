#version 330 core

uniform sampler2D u_image;
uniform vec2 u_step;          // distance between samples in texture coordinates

out vec4 color;

void main() {
    vec2 uv = gl_FragCoord.xy / vec2(textureSize(u_image, 0));
    float weights[5] = float[](0.227027, 0.194595, 0.121622, 0.054054, 0.016216);
    vec3 sum = texture(u_image, uv).rgb * weights[0];
    for (int i = 1; i < 5; i++) {
        sum += (texture(u_image, uv + u_step * float(i)).rgb
              + texture(u_image, uv - u_step * float(i)).rgb) * weights[i];
    }
    color = vec4(sum, 1.0);
}
