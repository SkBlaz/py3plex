A Three-Mode Commuter Network
=============================

An edge between stations can mean a metro ride, a bus connection or a walk.
Removing mode labels permits routes that may require transfers the reduced
graph no longer charges for. Retaining modes introduces another choice:
what does a transfer cost, and can every traveler make it?

The running fixture has five stations, three route modes and three-minute
identity transfers. The route table and construction function appear in
:ref:`data-loading-chapter`. Its metro layer is a path, so its degree and
betweenness have hand-checkable values. Bus routes add shortcuts; transfer
costs determine whether those shortcuts improve a journey.

The social comparison holds degree or betweenness fixed while changing
representation, then applies coverage separately. The transport comparison
changes metro cost while preserving station pairs and transfer rules.
Its negative control uses identical layers: projection preserves the
route-degree ranking, so that target does not require replica states.
