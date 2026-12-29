// The same for the small cells of the figure. Water is never looked at here: the figure has
// no reflection. A scene that wants one puts the figure into `world` as well.
uniform vec4 u_bounds;   // a ball around the figure
layout(location = 0) out vec4 A;
layout(location = 1) out vec4 B;

void main() {
    A = vec4(0);
    B = vec4(0, -1, 1e3, 0);
    vec3 rd = ray(u_origin + gl_FragCoord.xy * u_cell);
    vec3 oc = u_eye - u_bounds.xyz;
    float b = dot(oc, rd), q = dot(oc, oc) - u_bounds.w * u_bounds.w;
    if (b * b < q) return;
    float half_way = sqrt(b * b - q);
    vec2 h = march_figure(u_eye, rd, max(-b - half_way, .1), -b + half_way, 110);
    float tw = rd.y < -1e-4 ? (u_water - u_eye.y) / rd.y : 1e3;
    if (h.y <= 0. || h.x > tw) return;
    vec2 front = march_world(u_eye, rd, .3, h.x, 90);
    if (front.y > 1.6 && front.x < h.x - .02) return;   // something stands before it
    vec3 p = u_eye + rd * h.x, col;
    float material, l = shade(p, rd, h.y, col, material);
    vec3 own = figure_space(p);
    A = vec4(col, l);
    B = vec4(material, -1., h.x, letter_at(own.xy + own.z * vec2(.37, .11), h.x));
}
