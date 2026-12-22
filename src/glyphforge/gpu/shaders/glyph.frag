#version 330 core

uniform usampler2D u_glyph;   // (cols, rows) atlas index per cell
uniform sampler2D u_fg;       // (cols, rows)
uniform sampler2D u_bg;       // (cols, rows)
uniform sampler2D u_atlas;    // glyph coverage, u_columns glyphs per row
uniform ivec2 u_cell;         // cell size in pixels
uniform ivec2 u_origin;       // top-left pixel of the grid
uniform ivec2 u_size;         // target size in pixels
uniform int u_columns;
uniform vec3 u_margin;        // color outside the grid
uniform bool u_overlay;       // leave the picture alone where there is nothing to draw

const int CLEAR = 65535;      // see core/frame.py

out vec4 color;

void main() {
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    pixel.y = u_size.y - 1 - pixel.y;                 // y down, like the grid
    pixel -= u_origin;
    ivec2 cell = pixel / u_cell;
    if (any(lessThan(pixel, ivec2(0))) || any(greaterThanEqual(cell, textureSize(u_glyph, 0)))) {
        if (u_overlay) discard;
        color = vec4(u_margin, 1.0);
        return;
    }
    int glyph = int(texelFetch(u_glyph, cell, 0).r);
    if (glyph == CLEAR) discard;
    ivec2 tile = ivec2(glyph % u_columns, glyph / u_columns) * u_cell;
    float coverage = texelFetch(u_atlas, tile + pixel - cell * u_cell, 0).r;
    vec3 fg = texelFetch(u_fg, cell, 0).rgb;
    vec3 bg = texelFetch(u_bg, cell, 0).rgb;
    color = vec4(mix(bg, fg, coverage), 1.0);
}
