# Finding Patterns

`itgm mine` finds the patterns that compress a data graph or a [collection of
graphs](#collections-of-graphs) best, and `itgm results` reads what it saved. This page
shows both, and the same in Python, on two versions of the dissertation's toy example.
Run the examples from the repository's root folder. [Mining](../theory/mining.md)
explains how the search works, but nothing here needs it.

A pattern $H$ is scored by $L(H) + L(D \mid H)$: the bits to send the pattern, plus the
bits to send the data graph $D$ compressed by the pattern's instances (see
[Scoring a Pattern](command-line.md#scoring-a-pattern)). The bits it saves are $L(D)$,
the bits to send the data by itself, minus that total. Each pattern is scored on its
own. The search does not look for patterns that work well together.

## The Toy Example with Single Labels

The graph [`toy-labeled-graph`](../examples/toy-labeled-graph/) describes eight people
and their friendships. Each vertex has one label, so a person's age, gender and income
are vertices of their own, joined to the person:

![The labeled graph toy-labeled-graph](../examples/toy-labeled-graph/toy-labeled-graph.svg)

The three best patterns with up to 3 edges:

```console
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --max-size 3 --top 3
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     48       3     10         43    441     484    99
2     71       3     3          43    448     491    92
3     24       2     4          29    481     510    73
searched up to size 3: it reached max_size 3
```

The columns are the pattern's rank, its number in this search, its size, how many
instances it has in the data, $L(H)$, $L(D \mid H)$, their total and the bits saved.
Instances may overlap. The data is compressed by a set of them that does not. Only
patterns that save bits are listed, so there can be fewer than `--top` asks for.

To see the patterns themselves, save the search in a folder with `--output`. The folder
must be new or empty:

```console
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --max-size 3 --top 3 --output people
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     48       3     10         43    441     484    99
2     71       3     3          43    448     491    92
3     24       2     4          29    481     510    73
searched up to size 3: it reached max_size 3
$ itgm results show people 48
pattern  size  instances  L(H)  L(D|H)  total  saved
48       3     10         43    441     484    99

graph 4
v 0 0
v 1 0
v 2 1
v 3 3
u 0 1 : 0
u 0 2 : 1
u 0 3 : 2

chosen instances (4 of 4):
i 0 1 8 9 : 0 12 13
i 3 2 17 18 : 4 21 22
i 6 4 26 27 : 8 30 31
i 7 5 29 30 : 10 33 34
$ itgm results show people 71
pattern  size  instances  L(H)  L(D|H)  total  saved
71       3     3          43    448     491    92

graph 4
v 0 0
v 1 1
v 2 3
v 3 6
u 0 1 : 1
u 0 2 : 2
u 0 3 : 3

chosen instances (3 of 3):
i 0 8 9 10 : 12 13 14
i 3 17 18 19 : 21 22 23
i 7 29 30 31 : 33 34 35
```

Label numbers are those of the data file, and its [label
file](../examples/toy-labeled-graph/toy-labeled-graph.labels) gives their names. Pattern
48 is a person (label 0) in their 20s (1) and male (3), with a friend. Pattern 71 is a
person in their 20s who is male with a medium income (6). Pattern 24 is pattern 48
without the friend.

These are the same three patterns that the dissertation reports for SUBDUE, in another
order. SUBDUE put the one with the friendship last, below two patterns made only of
attributes. Under ITGM's lossless score it comes first.

Larger patterns save more. Without `--max-size`, the search goes on until no larger
pattern has two instances that do not overlap, or until the next size may not fit in
memory. On this graph it ends after size 12 in about 10 seconds. The best pattern then
has 12 edges and saves 183 bits: four people, with three friendships and nine
attributes, whose two instances cover everyone.

## The Toy Example with Multi-Labels

In [`toy-multi-labeled-graph-pattern`](../examples/toy-multi-labeled-graph-pattern/),
the same people have their name, gender, age group and income as labels, and every edge
is a friendship:

![The multi-labeled graph toy-multi-labeled-graph-pattern](../examples/toy-multi-labeled-graph-pattern/toy-multi-labeled-graph-pattern.svg)

A pattern may use any of these labels, but at least one for each vertex. Its **size** is
its number of edges plus its labels beyond the first on each vertex and edge, so a path
of 2 edges with 3 vertices and 4 labels has size 3.

```console
$ itgm mine docs/examples/toy-multi-labeled-graph-pattern/toy-multi-labeled-graph-pattern.itgm --max-size 4 --top 4 --output friends --extension-graph --save-instances all
L(D) = 207
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     317      4     3          46    154     200    7
2     318      4     3          46    154     200    7
3     397      4     2          46    154     200    7
4     398      4     2          46    154     200    7
searched up to size 4: it reached max_size 4
$ itgm results show friends 317
pattern  size  instances  L(H)  L(D|H)  total  saved
317      4     3          46    154     200    7

graph 4
v 0 8
v 1 8
v 2 9
v 3 10
u 0 1 : 0
u 0 2 : 0
u 1 3 : 0
u 2 3 : 0

parents: 133 135 137 180
children: none

instances (3 of 3):
i 0 1 2 3 : 0 1 2 4
i 3 1 2 0 : 2 4 0 1
i 6 7 4 5 : 11 8 10 7
```

Pattern 317 is a ring of four friends in which two neighbors are male (8), one is
female (9) and one is in their 20s (10). Every pattern here saves few bits, because the
data has 15 labels and little repeats. No two people share a name, for one.

An instance says which data vertex plays each pattern vertex, and so which of the
vertex's labels the pattern uses. The first two instances above are on the same four
people and use different labels, so the search counts both. (`itgm score` counts the
places instead, 2.) They overlap, so at most one of them is used to compress.

## Saved Results

The folder that `--output` names holds the data, the patterns with their scores,
and their instances. [Results Folders](file-formats.md#results-folders) lists the
files. By default these are the best patterns and the instances chosen for their scores.

| Option | Saves |
| --- | --- |
| `--save-instances none`, `chosen` or `all` | no instances, those chosen for the score (the default), or every one |
| `--extension-graph` | every pattern that was searched, not only the best, and which ones grow into which |
| `--combine` | all instances in one file, instead of one for each size |

`itgm results` has six actions. `show`, above, prints one pattern. `list` prints a table
of all of them, which `--sort` orders by `saved`, `total`, `size`, `instances` or `id`:

```console
$ itgm results list friends --sort instances --limit 3
pattern  size  instances  L(H)  L(D|H)  total  saved
49       2     11         29    192     221    -14
66       2     11         29    198     227    -20
135      3     11         42    165     207    0
```

`info` prints the settings and the sizes that were searched:

```console
$ itgm results info people
state              finished: it reached max_size 3
run number         8cd2cca30183062d
L(D)               583
patterns saved     3
directedness       undirected
hyper              no
multi              no
loops              no
vertex labels      single
undirected labels  single
directed labels    none
top k              3
min instances      2
duplicates         auto
automorphisms      canonical
selection          two-stage
mode               lossless
integer code       delta
count code         k-n+1
canonical form     refined
theoretical        no
save instances     chosen
extension graph    no
max size           3
max disk           none
combine            no
rescore            50

size  patterns  instances
0     8         32
1     8         36
2     15        117
3     41        435
```

`export` writes a pattern and its instances to files that the other commands read:

```console
$ itgm results export friends 317 -o ring
ring.itgm
ring.instances
ring.labels
$ itgm score docs/examples/toy-multi-labeled-graph-pattern/toy-multi-labeled-graph-pattern.itgm ring.itgm
instances  2 of 2 (best set)
L(H)       46
L(D|H)     154
total      200
L(D)       207
ratio      0.966
```

`combine` joins the files of all sizes later, and `check` compares every checksum:

```console
$ itgm results combine friends
combined into all.instances.bin
$ itgm results check friends
no problems found
```

## Long Searches

The number of instances grows quickly with the size of the patterns, often 5 to 9 times
with each edge. These options keep a search within bounds:

| Option | Does |
| --- | --- |
| `--max-size N` | searches no pattern larger than `N` |
| `--min-instances N` | skips patterns with fewer than `N` instances that do not overlap, and everything larger that contains them (2 by default) |
| `--min-graphs N` | in a [collection](#collections-of-graphs), skips patterns that are in fewer than `N` graphs, and everything larger that contains them (1 by default) |
| `--output FOLDER` | keeps the instances on the disk instead of in memory |
| `--max-disk SIZE` | the most that the folder may take up, such as `20GB` (by default 10 GB, or less if the disk has little space) |
| `--rescore N` | how many patterns of each size are scored a second time with the better method (50 by default, or twice the beam width if that is more); fewer is faster, more can find better patterns |
| `--selection greedy` | scores every pattern with the fastest method only, see [Choosing the Instances](../theory/compression.md#choosing-the-instances) |

Without `--max-size`, the search stops by itself before a size that may not fit: more
than 1,000,000 instances in memory, or more than `--max-disk` allows. The last line says
so. A search with a folder can be interrupted at any time, even by a crash, and goes on
from the last size it finished:

```bash
itgm mine --resume results --max-disk 50GB
```

Only `--max-size` and `--max-disk` can be changed then. A search that did all it was
asked cannot be resumed. The searches that [extend one pattern at a
time](#one-pattern-at-a-time) differ a little in this.

### Beam Search

`--search beam` scores every pattern it builds, like the full search, but builds the
next size only from the best 50 patterns of each size, or as many as `--beam-width` says:

```console
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --top 1 --search beam
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     841      12    4          181   219     400    183
searched up to size 13: no pattern grown from the beam has enough instances
beam width 50: other patterns were not extended and may be better
```

This is the best pattern of the full search, found by building fewer than half as many
patterns. With `--beam-width 10`, the search misses it and ends with one that saves 150
bits. The last line is printed whenever a size had more patterns than were extended, so
without it, nothing was missed.

A beam search helps the most when a graph has many different patterns, and it reaches
larger ones than the full search can. On a random graph with 100 vertices, 200 edges and
4 vertex labels, the full search stops after size 5, because size 6 might not fit in
memory, and its best pattern saves 318 bits. A beam search reached size 17 in a minute,
with a pattern of 14 edges that saves 493. It may go on for a long time, so give it a
`--max-size`, or stop it with [`watch`](#watch). It helps less when a graph has few
patterns with many instances each: the time then goes to scoring, and a beam scores every
pattern that it builds. [Mining](../theory/mining.md#beam-search) compares widths on
several graphs.

### One Pattern at a Time

Three searches extend one pattern at a time instead of one size, so they reach large
patterns early:

- `--search best-first` always extends the best pattern found so far.
- `--search depth-first` extends the best of those that came from the last one, and goes
  back when there are none.
- `--search random` goes from small patterns to large ones by random walks, and extends
  the first one on its way that was not extended yet.

They stop once they have found `--max-patterns`:

```console
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --top 1 --search best-first --max-patterns 200
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     92       12    4          181   219     400    183
searched up to size 13: it reached max_patterns 200
```

Patterns are numbered from 0 in the order they are found, so the best one of the full
search was the 93rd here. The full search finds it as the last of 1,993.

With neither `--max-patterns` nor `--max-size`, the limit is 10,000 patterns. With only
`--max-size`, there is none, and the search ends when no pattern is left to extend. It
has then found what the full search finds, and the patterns only have other numbers.
In memory and without `--max-size`, a pattern is left out if extending it could bring
more than 1,000,000 instances into memory; the last line says how many were. With
`--output`, that limit does not exist.

Best-first and depth-first search are good at finding a good pattern fast, and can then
spend a long time on patterns that look much like it. On the random graph above,
best-first search found a pattern that saves 350 bits within a second, but nothing better
than 352 within a minute. A beam search was slower at first and then overtook it, with 491
bits. Depth-first search dives to very large patterns, which take long to extend.

A random search gets away from such patterns. At each step of a walk, it draws 8 of the
patterns one step larger and goes to the best of them. `--draws` changes the 8: with 1,
the walk is fully random, and with more it is less so. The same `--seed` gives the same
walks, and it is 0 if you do not give one. On the random graph, four seeds found 365 to
400 bits in a minute. Trying several seeds is a good use of a random search:

```console
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --top 1 --search random --seed 1 --max-patterns 500
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     188      12    4          181   219     400    183
searched up to size 13: it reached max_patterns 500
```

If a search is slow at large patterns, try `--selection greedy`, which scores them faster.
[Mining](../theory/mining.md#one-pattern-at-a-time) compares them all.

With `--output`, these searches write the instances that do not fit in memory to the
disk, and can go on later with more patterns:

```console
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --top 1 --search best-first --max-patterns 50 --output first
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     35       5     4          68    374     442    141
searched up to size 8: it reached max_patterns 50
go on with: itgm mine --resume first --max-patterns N
$ itgm mine --resume first --max-patterns 200
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     92       12    4          181   219     400    183
searched up to size 13: it reached max_patterns 200
go on with: itgm mine --resume first --max-patterns N
```

This is the result from above, as if the search had never stopped. `--max-disk` can be
changed too, but not `--max-size`, because larger patterns were left out all along. If
the folder is full and there is no `--max-size`, the search stops and can be resumed with
more room.

The folder is brought up to date every five minutes and when the search ends. A search
that is interrupted or crashes in between goes on from the last time, so it can lose a
few minutes. In between, `itgm results` shows the search as it was then.

### Starting from Your Own Patterns

If you know what you are looking for, give the search one or more **initial patterns**.
It finds all their instances and grows only from those, so every pattern it finds
contains an initial one. Here, the search starts from pattern 71 above, a person in their
20s who is male with a medium income:

```console
$ itgm results export people 71 -o person
person.itgm
person.instances
person.labels
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --top 1 --initial-patterns person.itgm
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     233      12    4          181   219     400    183
searched up to size 13: no larger pattern has enough instances
```

This is the best pattern of the full search, which found it as the last of 1,993 patterns.
Here it was the 234th. Nothing that contains an initial pattern is missed, and its score is the same
as in the full search. If the best pattern contains none of them, it is not found.

The file is a graph file like the data, in any format that ITGM reads, and each graph in it
is one initial pattern, unless `--pattern-graph N` picks one. Every pattern has to be
connected. If both files have label names, labels are matched by name, and otherwise by
number. An initial pattern can be a single vertex or as large as you like, but no larger
than `--max-size`. One that has too few instances is left out, like any other pattern.

All kinds of search can start this way. It also makes long searches shorter, because fewer
patterns are built. On the random graph above, the full search stops after size 5. From a
pattern of 2 edges with 7 instances, it goes on to size 7. A folder keeps the initial
patterns, so `--resume` does not need them again.

### Other Options

`--duplicates` and `--automorphisms` choose between ways to do the same work. They change
the time and memory a search takes, not what it finds; see
[Mining](../theory/mining.md#comparison). `--mode` and the
[options of the code](command-line.md#choosing-the-code) work as in `itgm score`.

## Collections of Graphs

If the data file has several graphs, `itgm mine` looks for the patterns that compress all
of them together best. The collection [`molecules`](../examples/molecules/) has six
molecules without their hydrogen atoms. Vertices are atoms, and edges are single or double
bonds:

![The collection molecules](../examples/molecules/molecules.svg)

```console
$ itgm mine docs/examples/molecules/molecules.itgm --top 3 --output shared
L(D) = 301
rank  pattern  size  instances  graphs  L(H)  L(D|H)  total  saved
1     21       4     4          4       46    154     200    101
2     22       5     3          3       57    163     220    81
3     15       3     5          4       36    205     241    60
searched up to size 6: no larger pattern has enough instances
$ itgm results show shared 21
pattern  size  instances  graphs  L(H)  L(D|H)  total  saved
21       4     4          4       46    154     200    101

graph 5
v 0 0
v 1 0
v 2 1
v 3 2
v 4 1
u 0 1 : 0
u 0 2 : 0
u 1 3 : 0
u 0 4 : 1

chosen instances (4 of 4):
graph 0
i 2 1 4 0 3 : 1 3 0 2
graph 1
i 2 1 4 0 3 : 1 3 0 2
graph 2
i 2 1 4 0 3 : 1 3 0 2
graph 3
i 2 1 4 0 3 : 1 3 0 2
```

The best pattern is the shaded part of the picture: the backbone that the four amino acids
share. It saves a third of the bits. Ethanol and urea do not have it, and are [sent as they
are](../theory/compression.md#collections-of-graphs).

The new column `graphs` says how many of the graphs have the pattern, and `instances`
counts those in all graphs. Pattern 15 has more instances than graphs because serine has two
of them. The instances are printed under the number of their graph, counting from 0, and
their vertices and edges are numbered within that graph.

`--min-graphs N` leaves out patterns that are in fewer than `N` graphs, with everything
larger that contains them:

```console
$ itgm mine docs/examples/molecules/molecules.itgm --top 3 --min-graphs 5
L(D) = 301
rank  pattern  size  instances  graphs  L(H)  L(D|H)  total  saved
1     7        2     6          5       24    236     260    41
2     4        1     6          5       17    276     293    8
3     5        1     6          5       17    283     300    1
searched up to size 3: no larger pattern has enough instances
```

Now the best pattern is two carbons and an oxygen joined by single bonds, which every
molecule but urea has. It saves much less: what is in the most graphs is often not what
explains them best. The option only filters, so the patterns that are left keep their
scores and their order. The minimum is 1 by default, because a pattern can be worth
reporting even if all its instances are in one graph. `--min-instances` counts the disjoint
instances in all graphs together, so with its default of 2, one in each of two graphs is
enough.

`--graph I` searches only graph `I`. The graphs may be of [different
types](../theory/compression.md#one-type-for-every-graph), but whether the vertices, or
the edges of one kind, have labels must be the same in all of them. Every kind of search,
`--output`, `--resume` and [initial patterns](#starting-from-your-own-patterns) work as
for a single graph.

## In Python

`mine` takes the same settings and returns a `MiningResult`:

```pycon
>>> from itgm.io import read_dataset
>>> from itgm.mining import mine
>>> folder = "docs/examples/toy-labeled-graph/toy-labeled-graph"
>>> data = read_dataset(folder + ".itgm", labels=folder + ".labels")
>>> result = mine(data, top_k=3, max_size=3)
>>> result.uncompressed, result.largest_size, result.stopped
(583, 3, 'it reached max_size 3')
>>> for p in result.patterns:
... 	names = [data.label_maps.vertex.name(x) for v in p.graph.vertex_labels for x in v]
... 	print(p.id, p.size, p.num_instances, p.bits_saved, names)
48 3 10 99 ['Person', 'Person', '20s', 'Male']
71 3 3 92 ['Person', '20s', 'Male', 'Medium']
24 2 4 73 ['Person', '20s', 'Male']
```

`complete` says whether everything that the settings allow was searched, and `optimal`
whether a pattern's instances are proven to be the best choice:

```pycon
>>> best = result.patterns[0]
>>> result.complete, best.optimal, best.pattern_length, best.data_length, best.mdl
(True, True, 43, 441, 484)
>>> best.instances[0]
Instance(vertices=[0, 1, 8, 9], edges=[0, 12, 13])
```

With `output`, the search uses the disk, `resume(folder)` goes on with a stopped search,
and `open_run` reads a folder without loading its instances. A search in memory can be
saved afterwards with `save`:

```pycon
>>> from itgm.mining import open_run
>>> result = mine(data, max_size=3, extension_graph=True, save_instances="all")
>>> result.save("saved")
>>> with open_run("saved") as run:
... 	best = run.top[0]
... 	print(best.id, len(run.instances(best.id)), run.parents(best.id))
48 10 [17, 19, 24]
```

`Miner` searches one size at a time, for programs that decide how far to go:

```pycon
>>> from itgm.mining import Miner
>>> miner = Miner(data, top_k=1)
>>> while miner.size < 3 and not miner.finished:
... 	miner.step()
... 	best = miner.result().patterns
... 	print(miner.size, [(p.id, p.bits_saved) for p in best])
0 []
1 [(9, 26)]
2 [(24, 73)]
3 [(48, 99)]
```

`search="beam"` and `beam_width` ask for a [beam search](#beam-search), and `exhaustive`
says whether a search is sure to have missed nothing that its other settings allow:

```pycon
>>> beam = mine(data, top_k=3, max_size=3, search="beam", beam_width=5)
>>> [p.bits_saved for p in beam.patterns], beam.complete, beam.exhaustive
([99, 92, 73], True, False)
>>> beam = mine(data, top_k=3, max_size=3, search="beam")
>>> beam.exhaustive, beam == mine(data, top_k=3, max_size=3)
(True, True)
```

`search="best-first"`, `"depth-first"` and `"random"` ask for the
[searches that extend one pattern at a time](#one-pattern-at-a-time), and
`max_patterns` says when they end:

```pycon
>>> first = mine(data, top_k=3, search="best-first", max_patterns=100)
>>> [p.bits_saved for p in first.patterns], first.complete, first.stopped
([183, 157, 157], False, 'it reached max_patterns 100')
>>> first = mine(data, top_k=3, max_size=3, search="best-first")
>>> [p.bits_saved for p in first.patterns], first.complete
([99, 92, 73], True)
>>> walks = mine(data, top_k=3, search="random", draws=4, seed=1, max_patterns=300)
>>> [p.bits_saved for p in walks.patterns]
[183, 157, 157]
```

With an `output`, `resume(folder, max_patterns=N)` goes on until there are `N`. With a
`Miner`, each `step` after the first extends one pattern, and `skip` leaves the next one
out.

`search="branch-and-bound"` is only in the libraries, not in the command-line tools. It
finds the same best patterns as a full search with a `max_size`, but does not score those
that provably cannot be among the best or lead to one that is:

```pycon
>>> few = mine(data, top_k=1, max_size=7, search="branch-and-bound")
>>> every = mine(data, top_k=1, max_size=7)
>>> [p.bits_saved for p in few.patterns], [p.bits_saved for p in every.patterns]
([141], [141])
>>> sum(x.patterns for x in few.sizes), sum(x.patterns for x in every.sizes)
(167, 1384)
```

It needs an undirected graph without hyperedges, loops, parallel edges or several labels
on one vertex or edge, and has no results folder, extension graph, `importance` or
`filter`. It is worth it for a small graph with many different patterns and a `max_size`
of about 5 to 7, and slower than the full search in most other cases.
[Mining](../theory/mining.md#branch-and-bound) has the proof and some times.

`initial_patterns` takes one graph or several to [start
from](#starting-from-your-own-patterns). Here, one is a man with a high income:

```pycon
>>> from itgm import Graph, UndirectedEdge
>>> vertex, edge = data.label_maps.vertex.index, data.label_maps.undirected.index
>>> man = Graph(
... 	3,
... 	[
... 		UndirectedEdge([0, 1], [edge("Gender")]),
... 		UndirectedEdge([0, 2], [edge("Income")]),
... 	],
... 	[vertex("Person"), vertex("Male"), vertex("High")],
... )
>>> result = mine(data, max_size=3, initial_patterns=man)
>>> for p in result.patterns:
... 	names = [data.label_maps.vertex.name(x) for v in p.graph.vertex_labels for x in v]
... 	print(p.id, p.size, p.bits_saved, names)
1 3 20 ['Person', 'Male', 'High', 'Person']
0 2 4 ['Person', 'Male', 'High']
```

A graph has label numbers only. A dataset, as `read_dataset` gives, can also have label
names, and these are matched with those of the data.

A `Dataset` with several graphs is searched as a [collection](#collections-of-graphs), and
`min_graphs` is the fewest that must have a pattern. A pattern's `num_graphs` says how
many do:

```pycon
>>> folder = "docs/examples/molecules/molecules"
>>> molecules = read_dataset(folder + ".itgm", labels=folder + ".labels")
>>> result = mine(molecules, top_k=3, min_graphs=2)
>>> for p in result.patterns:
... 	print(p.id, p.size, p.num_instances, p.num_graphs, p.bits_saved)
21 4 4 4 101
22 5 3 3 81
15 3 5 4 60
```

`instances` numbers the vertices of all graphs in one sequence, those of graph 0 first,
and the edges likewise. `instances_by_graph` has a list for each graph instead, with that
graph's own numbers:

```pycon
>>> best = result.patterns[0]
>>> best.instances[1]
Instance(vertices=[7, 6, 9, 5, 8], edges=[5, 7, 4, 6])
>>> [len(instances) for instances in best.instances_by_graph]
[1, 1, 1, 1, 0, 0]
>>> best.instances_by_graph[1][0]
Instance(vertices=[2, 1, 4, 0, 3], edges=[1, 3, 0, 2])
```

`result.instances_by_graph(id)` does the same for all instances of a pattern, if they were
saved.

## Your Own Functions

You may know things about the data that $L(H) + L(D \mid H)$ does not. In Python, three
functions of your own can steer a search:

| Argument | Is called with | Does |
| --- | --- | --- |
| `importance` | a candidate pattern | returns a number; the patterns with the largest are the best |
| `filter` | a candidate pattern | says whether to keep, hide or prune it |
| `watch` | the status of the search | follows the search, and can stop it |

A candidate has the `graph`, `size`, `num_instances`, `mdl`, `bits_saved`,
`pattern_length`, `data_length` and `instances` of a pattern, like the patterns in a
result, and for a collection also `num_graphs` and `instances_by_graph`. It also has
`all_instances`, overlapping ones included, the whole `data`, and the
names of its labels: `vertex_names` and `edge_names` hold a set of names for each vertex
and each edge. The command-line tools do not take functions.

### Importance

In the toy example with single labels, ages, genders and incomes are vertices, joined to a
person by an edge. That structure is artificial: only the `Friend` edges join two people.
Two of the three best patterns above are made of attributes alone. This function scales
the bits that a pattern saves by its share of true structure:

```pycon
>>> def true_share(candidate):
... 	if not candidate.edge_names:
... 		return 0  # a single vertex
... 	friends = sum("Friend" in names for names in candidate.edge_names)
... 	return friends / len(candidate.edge_names)
>>> def importance(candidate):
... 	return candidate.bits_saved * true_share(candidate)
>>> def show(result):
... 	for p in result.patterns:
... 		names = [
... 			data.label_maps.vertex.name(x) for v in p.graph.vertex_labels for x in v
... 		]
... 		print(p.id, p.bits_saved, p.importance, names)
>>> show(mine(data, top_k=3, max_size=3))
48 99 None ['Person', 'Person', '20s', 'Male']
71 92 None ['Person', '20s', 'Male', 'Medium']
24 73 None ['Person', '20s', 'Male']
>>> show(mine(data, top_k=3, max_size=3, importance=importance))
48 99 33.0 ['Person', 'Person', '20s', 'Male']
51 62 20.666666666666664 ['Person', 'Person', '20s', 'Medium']
60 62 20.666666666666664 ['Person', 'Person', 'Male', 'Medium']
```

Three things to know when you write one:

- **Scale the bits saved, not the total.** The totals of all patterns are close to $L(D)$,
  so a small weight on them outweighs every real difference.
- **Bits saved can be negative,** and doubling a negative number makes it worse, not
  better.
- **With `importance`, patterns that save no bits are listed too** if they rank high
  enough. Their `bits_saved` shows it, and a filter can hide them.

The importance only ranks the patterns, and a full search still goes through all of them.
In a [beam search](#beam-search) it also decides which patterns are extended. A function
that gives many small patterns the same importance, such as the 0 above for those without
a friendship, then tells the beam little. Among equals, it keeps those with the smallest
$L(H) + L(D \mid H)$.

### Filter

A filter is called once for each pattern with enough instances. It returns:

| Answer | The pattern is reported | The pattern is extended |
| --- | --- | --- |
| `"keep"` or `True` | if it is one of the best | yes |
| `"hide"` | no | yes |
| `"prune"` or `False` | no | no |

Hide a pattern that is of no interest itself but can grow into one that is. A pattern
without a friendship can gain one later, so this hides it:

```pycon
>>> def with_friends(candidate):
... 	return "keep" if true_share(candidate) > 0 else "hide"
>>> show(mine(data, top_k=3, max_size=3, filter=with_friends))
48 99 None ['Person', 'Person', '20s', 'Male']
51 62 None ['Person', 'Person', '20s', 'Medium']
60 62 None ['Person', 'Person', 'Male', 'Medium']
```

Prune what should not be searched any further. This leaves out incomes, and more than
halves the patterns of size 3:

```pycon
>>> def no_income(candidate):
... 	return all("Income" not in names for names in candidate.edge_names)
>>> result = mine(data, top_k=3, max_size=3, filter=no_income)
>>> show(result)
31 99 None ['Person', 'Person', '20s', 'Male']
18 73 None ['Person', '20s', 'Male']
33 58 None ['Person', 'Person', '20s', 'Female']
>>> mine(data, max_size=3).sizes[3].patterns, result.sizes[3].patterns
(41, 18)
```

A pruned pattern can still be part of a larger one that is found, if that one can be built
from other parts. After pruning A–B, the path A–B–C is still built from B–C. Only a rule
that every larger pattern breaks too, like the one above, rules them all out (see
[Filtering](../theory/mining.md#filtering)). Pruning single vertices does not stop the
search from starting at their edges.

A pattern is scored when the filter first looks at its score. A filter that looks only at
the graph therefore also saves the time to score what it prunes.

### Watch

`watch` is called after each new pattern, after each pattern that was extended, and after
each size, with `event` set to `"pattern"`, `"extended"` or `"size"`. Its argument also has
the `size` being searched, how many patterns of it were `found`, how many of the size
before were `extended` out of `to_extend`, the `seconds` since the start, the new `pattern`,
and the `best` patterns of the sizes that are finished.

```pycon
>>> def watch(status):
... 	if status.event == "size":
... 		print(status.size, status.found, [p.bits_saved for p in status.best])
... 	if status.seconds > 60:
... 		status.stop("a minute is over")
>>> result = mine(data, top_k=2, max_size=3, watch=watch)
0 8 []
1 8 [26, 26]
2 15 [73, 42]
3 41 [99, 92]
```

A search that is stopped returns the best patterns of the sizes it finished. What it had
found of the next size is left out, so note patterns in `watch` if you need those too.
A best-first, depth-first or random search keeps everything it found, and reports no
finished sizes. `complete` is then `False`, and `stopped` gives the reason.

### With a Results Folder

A folder saves each pattern's importance and whether it was hidden, but it cannot save
the functions. A stopped search needs the same ones again, and a new `watch` if you want
one:

```pycon
>>> def stop_early(status):
... 	if status.event == "size" and status.size == 1:
... 		status.stop("this is enough for today")
>>> result = mine(data, max_size=3, output="mine", importance=importance, watch=stop_early)
>>> result.complete, result.stopped, result.largest_size
(False, 'this is enough for today', 1)
>>> from itgm.mining import resume
>>> result = resume("mine", importance=importance)
>>> result.complete, result.patterns[0].id, result.patterns[0].importance
(True, 48, 33.0)
```

An exception in one of your functions ends the search, and a search with a folder can be
resumed after that too. `itgm results list` shows the importance and sorts by it, but
`itgm mine --resume` cannot go on with a search that had `importance` or `filter`,
because it has no way to give them again.
