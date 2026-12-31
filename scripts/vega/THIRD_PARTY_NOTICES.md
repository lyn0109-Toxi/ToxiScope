# VEGA integration notices

ToxiScope obtains the unmodified VEGA1.2.6 engine directly from the official
[VEGA download service](https://www.vegahub.eu/download/vega-qsar-download/).
The engine, models and training data are not bundled or rehosted in this
repository. The official distributor identifies VEGA as GPL version3 and
provides a [source request contact](https://www.vegahub.eu/contacts/).
Keep the upstream notices inside the downloaded JAR. Re-distribution of that
binary requires complying with its GPL and bundled dependency licenses.

The original `VegaAmesRunner.java` bridge is provided under GPL-3.0-or-later.
Its source is this directory; the [GPL text](https://www.gnu.org/licenses/gpl-3.0.html)
governs that file. The Python application communicates with the bridge through
a separate local process. This notice does not relicense unrelated files.

The headless API layout was checked against the independently published
[GPL3 command-line integration](https://github.com/ideaconsult/quarkus-vega-cli)
and the official JAR. ToxiScope does not copy or bundle that wrapper.

When a JDK compiler is not installed, the adapter may obtain the pinned
`org.eclipse.jdt:ecj:3.40.0` compiler from Maven Central. ECJ is an Eclipse JDT
artifact under the [Eclipse Public License2.0](https://www.eclipse.org/legal/epl-2.0/).
It is used on the server to compile the bridge and is not rehosted here.

The selected model is **Mutagenicity (Ames test), KNN/Read-Across1.0.1**.
Its [official QMRF](https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_KNN_MUTA.pdf)
describes an Ames endpoint, neighbor-weighted classification and applicability
indices. Section3.5 contains inconsistent rat-carcinogenicity wording; preserve
this documentation issue for expert review. Reported validation statistics
belong to the model developer and are not a ToxiScope reproduction.

No probability calibration, independent complementarity to ToxiScope rules,
substance-specific acceptable intake or final ICH M7 classification is
established by this integration. A favorable AD index is not a probability of
safety. Model-negative results are not negative experimental observations.
