"""Outward bounds of obstacle positions in a translating body's coordinates."""
import math

def window(box,start,end,guard):
    if len(box)!=6 or len(start)!=3 or len(end)!=3 or guard<0:
        raise ValueError('Invalid relative-window dimensions')
    if not all(math.isfinite(x) for x in (*box,*start,*end,guard)):
        raise ValueError('Nonfinite relative-window parameters')
    if any(box[i]>box[i+3] for i in range(3)):
        raise ValueError('Reversed obstacle box')
    # For any linear interpolation u, obstacle_min-u >= lower and
    # obstacle_max-u <= upper. Rounding expands each subtraction outward.
    lower=[math.nextafter(math.nextafter(box[i]-max(start[i],end[i]),-math.inf)-guard,-math.inf) for i in range(3)]
    upper=[math.nextafter(math.nextafter(box[i+3]-min(start[i],end[i]),math.inf)+guard,math.inf) for i in range(3)]
    return tuple(lower+upper)
