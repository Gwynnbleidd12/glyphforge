// Follows rays through the shapes. Comes after the scene's own `shapes`.
uniform vec2 u_cell, u_origin;   // size of a cell and corner of cell (0, 0), in pixels

vec3 ray(vec2 pixel) {
    vec2 c = pixel / u_size * 2. - 1.;
    return normalize(u_forward + u_fov * (c.x * u_size.x / u_size.y * u_right + c.y * u_up));
}
vec2 march_world(vec3 o, vec3 d, float t, float far, int steps) {
    for (int i = 0; i < steps; i++) {
        vec2 h = world(o + d * t);
        if (h.x < .004 + .0014 * t) return vec2(t, h.y);
        t += h.x * .9;
        if (t > far) break;
    }
    return vec2(t, 0.);
}
vec2 march_figure(vec3 o, vec3 d, float t, float far, int steps) {
    for (int i = 0; i < steps; i++) {
        vec2 h = figure(o + d * t);
        if (h.x < .004 + .0012 * t) return vec2(t, h.y);
        t += h.x * .9;
        if (t > far) break;
    }
    return vec2(t, 0.);
}
// Which of the eight letters a point gets. The lattice lies in the world and is a little
// coarser than the cells at that distance, so a letter belongs to a place and not to a cell.
float letter_at(vec2 place, float t) {
    float cell = 2. * u_fov * t * u_cell.y / u_size.y;
    return hash1(floor(place / exp2(ceil(log2(max(cell * 1.2, .02))))));
}
vec2 place_of(vec3 p, float material) {
    return material < 4.5 ? p.xy + p.z * vec2(.37, .11) : p.xz;
}
