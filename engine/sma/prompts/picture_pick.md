Choose the pictures of a short video. First read the image <<sheet>>: each row is one scene, and the numbered tiles are the candidates for it.

<<scenes>>

For every row return one entry in `picks`:
- `scene`: the scene number of the row
- `choice`: the number of the best tile, or null when none is good enough
- `focus_x`: where the subject is from left (0) to right (1); the picture is cut to a tall frame around it
- `better_query`: only with null: other search words, 2 to 4 plain English words for something commonly photographed

A good picture shows what the words are about at first sight, is sharp, well lit and simple, and still works when cropped to a tall frame.
Reject: pictures of something else (a wrong picture is worse than none), text, watermarks, diagrams, collages, borders, screenshots, scans,
black-and-white archive shots, identifiable people as the main subject, anything violent, sexual or unpleasant.
Do not use the same or nearly the same picture twice.
