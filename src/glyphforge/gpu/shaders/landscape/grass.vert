uniform int u_mirrored;
uniform sampler2D u_bend;
uniform float u_patch;       // meters
uniform vec4 u_bend_area;   // corner and size
const float FARTHEST = 30.;   // meters; the dark begins here
in vec2 q;
in vec4 i;                  // place in its patch, two random numbers
out vec3 col;
out float along;

void main() {
    gl_Position = vec4(9, 9, 9, 1);
    float edge;
    vec2 g = spread(i.xy, u_patch, edge);
    vec4 land = ground_at(g);
    if (land.g < .03 || land.b < .01 || edge < .01 || (u_mirrored == 1 && land.g > .9)) return;
    vec3 b = vec3(g.x, land.r, g.y);
    vec3 away = b - u_eye;
    float deep = dot(away, u_forward);
    if (deep < 1.2) return;
    float dist = length(away), high = u_fov * deep;   // half of what is visible there
    if (abs(dot(away, u_right)) > high * u_size.x / u_size.y + .5) return;
    edge *= 1. - smoothstep(.62, 1., dist / FARTHEST);
    if (edge < .01) return;
    float gust = gust_at(g);
    float ht = (.19 + .24 * i.z) * land.b * edge * smoothstep(1.2, 2.6, deep);
    float lean = (i.w - .5) * .9 + .75 * (gust - .42) + .10 * sin(u_time * 2.3 + g.x * 2. + i.z * 6.);
    vec2 push = textureLod(u_bend, (g - u_bend_area.xy) / u_bend_area.zw, 0.).rg * (.75 + .5 * i.z);
    float flat_ = min(length(push), 1.);
    vec3 t = b + ht * vec3(lean * (1. - .6 * flat_) + push.x * 1.25, 1. - .72 * flat_, .12 + push.y * 1.25);
    if (u_mirrored == 1) {
        b.y = 2. * u_water - b.y;
        t.y = 2. * u_water - t.y;
        t.x += .03 * sin(u_time * 3. + g.y * 9.);
    }
    vec3 B = project(b), T = project(t);
    vec2 e = (T.xy - B.xy) * u_size;
    vec2 side = normalize(vec2(-e.y, e.x) + 1e-5);
    float k = u_size.y / 900.;
    float width = max(11. / B.z, 1.25) * k;
    col = grass_color(g, i.z, gust, land.a, dist);
    along = q.y;
    vec2 s = mix(B.xy, T.xy, q.y) + side * q.x * width * 2. / u_size;
    gl_Position = vec4(s, u_mirrored == 1 ? -1. : depth_of(dist - .12), 1);
}
