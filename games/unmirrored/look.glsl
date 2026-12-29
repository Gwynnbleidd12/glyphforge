// Light and colors that grass and water need too. Contract: gpu/shaders/landscape/common.glsl
uniform vec3 u_lamp;    // middle of the blade
uniform vec4 u_rings[16];   // x, z, age, strength

const vec3 RED = vec3(1., .20, .18);

vec3 glow(vec3 p) {
    vec3 l = u_lamp - p;
    return RED * .55 / (1. + 1.6 * dot(l, l));
}
vec3 grass_color(vec2 g, float random, float gust, float free, float dist) {
    float k = clamp(random * .55 + .75 * (free - .25) + .55 * (gust - .4), 0., 1.);
    vec3 col = mix(vec3(.07, .27, .19), vec3(.22, .60, .34), k);
    col = mix(col, vec3(.42, .12, .18), smoothstep(.60, .68, fbm(g * .6 + 31.)) * .75);
    vec3 l = u_lamp - vec3(g.x, 0, g.y);
    float a = .8 / (1. + 1.2 * dot(l, l));
    return col * mix(.95, .62, smoothstep(9., 24., dist)) + vec3(1., .12, .14) * a * .55 * (.35 + col);
}
// 0 and 1 flowers, 3 bats around the towers, 4 stars
void sprite(vec4 i, out vec3 p, out int mark, out vec3 col, out float size) {
    if (i.w < 2.) {
        float edge;
        vec2 g = spread(i.xy, 24., edge);
        vec4 land = ground_at(g);
        p = vec3(g.x + .12 * (gust_at(g) - .4), land.r + .20 + .12 * i.z, g.y);
        mark = i.w < 1. ? 7 : 8;
        col = fract(i.z * 7.) < .22 ? vec3(.95, .20, .26) : vec3(.80, .86, .92);
        size = land.g < .25 || land.b < .01 || edge < .5 || fbm(g * .7 + 20.) < .44 ? 0. : 95. / dot(p - u_eye, u_forward);
    } else if (i.w < 3.5) {
        float a = u_time * .45 + i.z * 40.;
        p = vec3(3.4 + (2.5 + 3. * i.z) * sin(a), 6.2 + 2.4 * fract(i.z * 9.) + .4 * sin(a * 3.), -7. + 2. * cos(a));
        mark = 10;
        col = vec3(.72, .62, .90);
        size = 170. * (.75 + .35 * sin(u_time * 14. + i.z * 60.)) / dot(p - u_eye, u_forward);
    } else {
        float around = 6.2832 * i.x, high = asin(.06 + .94 * i.y);
        p = u_eye + 62. * vec3(cos(around) * cos(high), sin(high), sin(around) * cos(high));
        mark = 11;
        col = vec3(.70, .76, 1.) * (.6 + .6 * i.z);
        size = 15.;
    }
}
