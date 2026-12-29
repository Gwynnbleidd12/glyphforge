// For things that are placed on the screen one by one.
uniform vec2 u_range;
vec3 project(vec3 p) {
    vec3 d = p - u_eye;
    float z = dot(d, u_forward);
    return vec3(dot(d, u_right) / (z * u_fov * u_size.x / u_size.y), dot(d, u_up) / (z * u_fov), z);
}
float depth_of(float distance) {
    return clamp((distance - u_range.x) / (u_range.y - u_range.x), 0., 1.) * 2. - 1.;
}
