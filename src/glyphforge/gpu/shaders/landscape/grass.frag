#version 330
uniform int u_mirrored;
uniform sampler2D u_world_b, u_figure_a;
uniform vec2 u_cell, u_origin, u_figure_cell, u_figure_origin;
in vec3 col;
in float along;
out vec4 color;
void main() {
    if (u_mirrored == 1) {   // only on water that nothing covers
        if (texelFetch(u_world_b, ivec2(floor((gl_FragCoord.xy - u_origin) / u_cell)), 0).x < 9.5
            || texelFetch(u_figure_a, ivec2(floor((gl_FragCoord.xy - u_figure_origin) / u_figure_cell)), 0).a > 0.)
            discard;
        color = vec4(col * vec3(.45, .55, .75), .8);
    } else color = vec4(col * (.55 + .6 * along), 1);
}
