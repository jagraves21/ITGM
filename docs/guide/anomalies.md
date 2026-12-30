# Finding Anomalies

A pattern that compresses a graph well says what is normal in it. The command `itgad`
(Information-Theoretic Graph Anomaly Detection) looks for the places that almost follow such
a pattern, and for extra parts at the places that do.

The method is GBAD, by William Eberle and Lawrence Holder. `itgad` is a separate program that
follows it, not their software, which is called `gbad`. [Anomalies](../theory/anomalies.md)
defines what it finds, names their papers, and says what `itgad` adds. If you use `itgad` in
your work, please cite their papers for the method.

## Two Steps

The graph [`orders`](../examples/orders/) holds seven orders:

![The graph orders](../examples/orders/orders.svg)

First, `itgm mine` finds the best patterns and saves them in a folder:

```console
$ itgm mine docs/examples/orders/orders.itgm --top 3 --output orders
L(D) = 394
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     16       3     5          40    149     189    205
2     11       2     7          27    177     204    190
3     13       2     5          27    239     266    128
searched up to size 5: no larger pattern has enough instances
```

Then `itgad` reads the data and the best pattern from the folder. This pattern is the
**norm**:

```console
$ itgad orders
norm      pattern 16
found in  5 places
covers    20 of 30 vertices

v 0 Order
v 1 Item
v 2 Payment
v 3 Customer
d 0 -> 1
d 0 -> 2
d 3 -> 0

changed and missing parts (2 of 2)
score  kind     frequency  cost  bits  vertices     changes
1      changed  1          1     10    13 15 16 14  vertex 16 is Voucher, not Payment
2      missing  1          2     7     22 24 - 23   missing vertex 2 : Payment; missing edge 1 (0 -> 2)

extra parts (3 of 3)
score     kind   frequency  cost  bits  vertices     changes
0.333333  extra  1          2     14    17 19 20 18  extra vertex 21 : Refund; extra edge 16 (17 -> 21)
0.666667  extra  2          2     14    4 6 7 5      extra vertex 8 : Coupon; extra edge 6 (4 -> 8)
0.666667  extra  2          2     14    25 27 28 26  extra vertex 29 : Coupon; extra edge 22 (25 -> 29)
```

The norm is an order with a customer, an item and a payment. It is found in five places, which
cover 20 of the 30 vertices. If a norm covers little of the data, it says little about what is
normal there, and so do its anomalies.

The norm is listed like a graph in an [`.itgm` file](file-formats.md#graph-files), but with
the names of the labels. Then come two lists, each with the most anomalous first:

- **Changed and missing parts** are places that almost have the norm. In one order, vertex 16
  is a voucher where the norm has a payment. Another order has nothing in place of the
  payment. The vertices `22 24 - 23` are those that play the norm's vertices 0, 1, 2 and 3,
  and the `-` is the missing one.
- **Extra parts** are edges at places that do have the norm, with the vertices that they bring:
  here, a refund and two coupons.

Vertices and edges are numbered from 0 in the order of the data's file. Those of a missing part
are the norm's, since the data does not have them.

## The Score

A **low score** is anomalous. For changed and missing parts it is the number of changes, the
`cost`, times the `frequency`, which is how many of the places found look the same. The missing
payment counts as two changes, a vertex and an edge. For extra parts it is their share of all
extra parts: one of three is a refund, and two of three are coupons. This is how GBAD scores
them. The two scores do not measure the same thing, so there are two lists.

### A Cost for Each Kind of Change

If some changes matter more to you than others, give them a cost with `--cost KIND=X`. The
kinds are `vertex-label`, `edge-label`, `missing-vertex`, `missing-edge`, `extra-vertex` and
`extra-edge`. Each costs 1 unless you say otherwise. Since the lowest score comes first, a
*lower* cost makes a kind of change *more* anomalous. Here, missing parts move to the top:

```console
$ itgad orders --kind changed --kind missing --cost missing-vertex=0.25 --cost missing-edge=0.25
norm      pattern 16
found in  5 places
covers    20 of 30 vertices

v 0 Order
v 1 Item
v 2 Payment
v 3 Customer
d 0 -> 1
d 0 -> 2
d 3 -> 0

changed and missing parts (2 of 2)
score  kind     frequency  cost  bits  vertices     changes
0.5    missing  1          0.5   7     22 24 - 23   missing vertex 2 : Payment; missing edge 1 (0 -> 2)
1      changed  1          1     10    13 15 16 14  vertex 16 is Voucher, not Payment
```

`--kind` picks what to look for: `changed`, `missing` or `extra`. Costs only change the order,
never what is found.

### Bits Instead of Costs

With `--score bits`, the score is how many bits it takes to describe the changes, times the
frequency. All kinds of anomalies are then measured in the same unit, so they are in one list.
`--top N` prints only the first `N`:

```console
$ itgad orders --score bits --top 3
norm      pattern 16
found in  5 places
covers    20 of 30 vertices

v 0 Order
v 1 Item
v 2 Payment
v 3 Customer
d 0 -> 1
d 0 -> 2
d 3 -> 0

anomalies (3 of 5)
score  kind     frequency  cost  bits  vertices     changes
7      missing  1          2     7     22 24 - 23   missing vertex 2 : Payment; missing edge 1 (0 -> 2)
10     changed  1          1     10    13 15 16 14  vertex 16 is Voucher, not Payment
14     extra    1          2     14    17 19 20 18  extra vertex 21 : Refund; extra edge 16 (17 -> 21)
```

The missing payment comes first, because it takes the fewest bits to say which of the norm's
three edges is missing. A changed label must also say what is there instead.
[Bits](../theory/anomalies.md#bits) describes the code.

## Choosing the Norm

`itgad` uses the best pattern of the folder unless `--pattern` names another one by its number.
Any connected graph can be the norm, too, even one that you wrote yourself. Then give the data
and the norm as files, without a folder:

```console
$ itgm results export orders 11 -o purchase
purchase.itgm
purchase.instances
purchase.labels
$ itgad docs/examples/orders/orders.itgm purchase.itgm --kind extra --top 4
norm      purchase.itgm
found in  7 places
covers    21 of 30 vertices

v 0 Order
v 1 Item
v 2 Customer
d 0 -> 1
d 2 -> 0

extra parts (4 of 9)
score     kind   frequency  cost  bits  vertices  changes
0.111111  extra  1          2     14    13 15 14  extra vertex 16 : Voucher; extra edge 12 (13 -> 16)
0.111111  extra  1          2     14    17 19 18  extra vertex 21 : Refund; extra edge 16 (17 -> 21)
0.222222  extra  2          2     14    4 6 5     extra vertex 8 : Coupon; extra edge 6 (4 -> 8)
0.222222  extra  2          2     14    25 27 26  extra vertex 29 : Coupon; extra edge 22 (25 -> 29)
```

This norm is an order without its payment. The payments are now extra parts themselves, but so
common that they come last, while a voucher and a refund come first.

## What Is Searched

**`--max-changes N`** is how many labels and edges of the norm may differ at one place, 1 by
default. A vertex that has lost all of its edges is missing too, which does not count here. With
more changes, the search takes longer and finds places that have less and less to do with the
norm.

**`--overlap`** keeps places that are left out otherwise. Take an order that has a payment and
also a coupon. Its payment can be taken away and the coupon put in its place, which gives a
place where "the payment is a coupon". That is an accident of what surrounds the norm and not
an anomaly, and in most graphs there are many of these. So a place that shares a vertex with
one that has the norm is left out by default, and so is an edge that belongs to a neighboring
place with the norm. Use `--overlap` if you expect real anomalies there.

**Extra parts** are always one edge, and every edge around the norm is one. They stand out in
data with regular surroundings, such as separate orders. In a dense network, where every place
has edges to all sorts of neighbors, the list is long and says little.

**`--max-instances N`** stops the search with an error if there are more places than this, a
million by default.

## Collections of Graphs

The data can be a [collection of graphs](mining.md#collections-of-graphs), such as the six
[`molecules`](../examples/molecules/). Both commands then work on all graphs together:

```console
$ itgm mine docs/examples/molecules/molecules.itgm --top 1 --output shared
L(D) = 301
rank  pattern  size  instances  graphs  L(H)  L(D|H)  total  saved
1     21       4     4          4       46    154     200    101
searched up to size 6: no larger pattern has enough instances
$ itgad shared --max-changes 2
norm      pattern 21
found in  4 places in 4 of 6 graphs
covers    20 of 32 vertices

v 0 C
v 1 C
v 2 O
v 3 N
v 4 O
u 0 1 : single
u 0 2 : single
u 1 3 : single
u 0 4 : double

changed and missing parts (1 of 1)
score  kind     frequency  cost  bits  graph  vertices   changes
4      missing  1          4     8     4      1 0 2 - -  missing vertex 3 : N; missing vertex 4 : O; missing edge 2 (1 3 : single); missing edge 3 (0 4 : double)

extra parts (3 of 3)
score  kind   frequency  cost  bits  graph  vertices   changes
1      extra  3          2     13    1      2 1 4 0 3  extra vertex 5 : C; extra edge 4 (1 5 : single)
1      extra  3          2     13    2      2 1 4 0 3  extra vertex 5 : C; extra edge 4 (1 5 : single)
1      extra  3          2     13    3      2 1 4 0 3  extra vertex 5 : C; extra edge 4 (1 5 : single)
```

The norm is the backbone that the four amino acids share. The new column `graph` says which
graph a place is in, counting from 0, and its vertices and edges are numbered within that
graph. Graph 4 is ethanol: it has the carbons and one oxygen of the backbone, but not the
nitrogen and the other oxygen. That is two missing edges, so it is only found with
`--max-changes 2`. Graph 5, urea, is too different to be a near match, and so it is not listed.
The line `found in` shows that some graphs do not have the norm.

Frequencies count the places in all graphs. The extra carbon that alanine, serine and cysteine
have is therefore the least anomalous kind of extra part here: all three are the same. With
`--graph I`, only graph `I` is searched.

## Both Steps in One Script

The two steps are separate because they are different programs, and because one search can be
used with several norms and settings. A short script can still run both:

```bash
#!/usr/bin/env bash
# Usage: find-anomalies.sh DATA FOLDER [options of itgad]
set -euo pipefail
data=$1
folder=$2
shift 2
itgm mine "$data" --output "$folder"
itgad "$folder" "$@"
```

## In Python

The two steps are the same: mine, then pass the result on.

```pycon
>>> from itgm.io import read_dataset
>>> from itgm.mining import mine
>>> import itgad
>>> data = read_dataset("docs/examples/orders/orders.itgm")
>>> best = mine(data).patterns[0]
>>> found = itgad.find_anomalies(data, best)
>>> found.num_instances, found.num_covered
(5, 20)
>>> for a in found.anomalies:
... 	print(a.kind, a.score, a.vertices, [c.kind.value for c in a.changes])
changed 1 (13, 15, 16, 14) ['vertex-label']
missing 2 (22, 24, None, 23) ['missing-vertex', 'missing-edge']
>>> for a in found.extras:
... 	print(a.kind, round(a.score, 3), a.extra_edge, a.frequency)
extra 0.333 16 1
extra 0.667 6 2
extra 0.667 22 2

```

`changes` says what is different: `where` is the vertex or edge, `label` the norm's label, and
`found` the label that is there.

```pycon
>>> change = found.anomalies[0].changes[0]
>>> change.where, change.label, change.found
(2, 3, 6)

```

The options have the names of the command's:

```pycon
>>> costs = itgad.Costs(missing_vertex=0.25, missing_edge=0.25)
>>> found = itgad.find_anomalies(data, best, costs=costs, kinds=["changed", "missing"])
>>> [(a.kind, a.score) for a in found.anomalies]
[('missing', 0.5), ('changed', 1.0)]
>>> found = itgad.find_anomalies(data, best, score="bits")
>>> [(a.kind, a.score) for a in found.by_bits()]
[('missing', 7), ('changed', 10), ('extra', 14), ('extra', 28), ('extra', 28)]

```

The data can also be a dataset with several graphs. Then `graph` of an anomaly says which one
it is in, and `num_graphs` of the findings how many have the norm.

A search that was saved in a folder works as well: `itgm.mining.open_run(folder)` has the
data in `dataset`, and the best patterns in `top`. [Using ITGM in C++](cpp.md#finding-anomalies) shows the C++
library.
