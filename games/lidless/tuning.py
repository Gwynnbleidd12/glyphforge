"""Every number that decides how LIDLESS feels. Save this file while playing to try a change.

Distances are in map tiles, times in seconds, speeds in tiles per second.
"""

# --- you ---------------------------------------------------------------------------------
WALK = 1.9
RUN = 3.3
START_TIME = 0.10  # how long it takes to get up to speed, and to stop
BODY = 0.24  # half width; doors are 1 wide
SENSITIVITY = 0.0022  # radians per mouse step
FOV = 74.0  # degrees
SWAY = 0.022  # how far the head moves up and down while walking; 0 turns it off
STRIDE = 1.6  # tiles per sway; two steps are heard in it

# --- the lantern ---------------------------------------------------------------------------
LIGHT = 1.25  # brightness right in front of you
FALLOFF = 0.05  # how fast it gets dark with distance
LIGHT_RADIUS = 11.0  # nothing is lit beyond this
BEAM = (0.75, 0.60)  # how narrow the light is, across and up; 0 is even
FLICKER = 0.05
LANTERN_LASTS = 3.5  # seconds until it breaks for good in the last level

# --- lamps on the walls ----------------------------------------------------------------------
LAMP = 1.35  # brightness on the wall behind it
LAMP_RADIUS = 5.5  # tiles; standing in this light you are seen even without your lantern
LAMP_REACH = 1.2  # E puts it out from here; it ducks when you are this close
LAMP_OUT = 0.35  # seconds until it is dark
LAMP_NOISE = 5.0  # tiles to walk; the Eye hears it go out from here

# --- stones --------------------------------------------------------------------------------
STONES = 3  # you can carry this many
STONE_REACH = 0.55  # you pick one up by walking over it
THROW = 9.0  # tiles per second; it comes down after about ten tiles
THROW_UP = 2.0
STONE_FALLS = 4.6
BOUNCE = 0.35  # speed left after a wall or the floor
STONE_NOISE = 14.0  # tiles to walk; the Eye hears it come down from here
STONE_HEARD = 18.0  # you do
STONE_HITS = 0.45  # it puts out a lamp when it passes this close

# --- doors -------------------------------------------------------------------------------
DOOR_REACH = 1.25  # opens for you and for the Eye from here
DOOR_TIME = 0.45  # to rise or to sink
DOOR_WAIT = 1.2  # stays open after the last one has left
DOOR_HEARD = 16.0  # you hear doors up to here: somebody else opened them

# --- what the Eye notices ------------------------------------------------------------------
NOTICE_LIT = 9.0  # sees you from here while the lantern is on
NOTICE_LAMP = 12.0  # sees you from here while you stand in the light of a lamp
NOTICE_DARK = 1.5  # and while it is off
NOTICE_GLOW = 4.5  # in the last level it also sees what its own red light falls on
VIEW_ANGLE = 110.0  # degrees, the cone that follows its gaze
TOUCH = 0.8  # bumping into it is noticed from any side
NOISE_EVERY = 0.40  # seconds between running steps
NOISE_REACH = 14.0  # tiles to walk, not through walls

# --- how the Eye behaves -------------------------------------------------------------------
WARNING = 0.8  # seconds it must see you before it hunts; never below FAIR
FAIR = 0.6
FORGETS = 1.6  # seconds until a glimpse is forgotten again
SUSPICIOUS = 3.0  # stares at a light that is gone, then gives up
LISTENS = 1.0  # stares towards a noise, then goes there
LOSES = 0.35  # seconds out of sight before a hunt becomes a search
SEARCH = 8.0  # seconds of looking around at the last known place
CORNERS = 3  # places it checks nearby
REST = 1.3  # seconds at a waypoint
PATROL_SPEED = 1.2
SEARCH_SPEED = 1.6
HUNT_SPEED = 2.4  # between WALK and RUN
CATCH = 0.75  # this close during a hunt

# --- the last level --------------------------------------------------------------------------
CHASE_WAIT = 1.5  # it stares this long after the last seal, then it comes
CHASE_SPEED = 2.75  # you run 3.3 and walk 1.9
CHASE_RADIUS = 9.0  # its light reaches farther then, so that you see where you run
BLINKS_EVERY = 5.5  # until the last seal it blinks, and its light with it
BLINK = 0.24

# --- what the Eye looks like ---------------------------------------------------------------
EYE_SIZE = 1.9  # tiles from corner to corner
GLOW = 0.9  # its red light on the walls, on patrol
GLOW_SHARP = 1.6  # and when it has noticed something
GLOW_RADIUS = 4.8
PUPIL_WIDE = 0.40
PUPIL_NARROW = 0.14

# --- the Still One ---------------------------------------------------------------------------
STILL_STEP = 0.9  # seconds in the dark before it is one tile closer; walking you do 1.7
STILL_SENSES = 40  # tiles to walk; farther away it does not know about you
STILL_NEAR = 2.0  # it reaches for you from here
STILL_WARNING = 1.0  # seconds the characters tremble before it takes you
STILL_HEARD = 16.0  # you hear it scrape up to here
STILL_LOUD = 0.9

# --- sound ---------------------------------------------------------------------------------
STEP_LOUD = (0.22, 0.70)  # walking, running; only running is heard by the Eye
HEART = (54.0, 150.0)  # beats per minute, Eye far away and right here
HEART_LOUD = (0.12, 0.85)
HEAR_EYE = (13.0, 1.5)  # the two distances for everything above and below
HUM = (0.06, 0.95)
ROOM = 0.22  # the dark itself, always there
HUM_BEHIND = 0.6  # quieter when it is behind you, so you can tell

# --- the level -----------------------------------------------------------------------------
REACH = 0.7  # takes the seal and opens the gate from here
CAUGHT_TIME = 1.8  # until the level starts again; at most 2
ESCAPED_TIME = 3.5  # the time is shown before the next level starts
END_DARK = 5.0  # after the last gate: nothing to see and nothing to hear
END_BLINK = 1.1
END_TIME = 7.6  # and then the title
INTRO = 1.6  # a level begins black, with its number
TOLD = 2.2  # how long the count of seals or stones is shown
