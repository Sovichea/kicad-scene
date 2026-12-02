# M03 assembly report

Board fingerprint: `914b78e392f36ed7e44e8debe414e48c61e7a39e84d06bdda9dd89bef47912f2`

| check | result |
| --- | --- |
| landmark max error | 0.0000 mm |
| outline delta x/y | 0.0000 / 0.0000 mm |
| PCB vs base interference | 0.0000 mm3 |
| PCB vs lid interference | 0.0000 mm3 |
| USB plug vs base | 0.0000 mm3 |
| USB plug vs obstructed base | 183.7500 mm3 |
| underside clearance | 0.500 mm |
| lowest component to floor | 1.560 mm |
| missing component fixture detected | True |
| obstructed connector detected | True |
| offset fixture detected | True |
| mirror fixture detected | True |

Interference uses exact BRep boolean intersections. Intended contacts (screw bosses, connector mating) are kept separate from unwanted interference.

## Assembly motion

| extra z | base interference |
| ---: | ---: |
| +10 mm | 5.4049 mm3 |
| +5 mm | 14.0157 mm3 |
| +2 mm | 0.0000 mm3 |
| 0 mm | 0.0000 mm3 |
| -1 mm | 46.7312 mm3 |

The static fit is clean, but the +10 mm and +5 mm insertion samples collide. The -1 mm sample is the underside-interference negative fixture. Assembly motion is a separate gate and is blocked until the insertion and removal path is collision-free.
