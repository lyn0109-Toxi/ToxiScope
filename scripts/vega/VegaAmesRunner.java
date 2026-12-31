/* SPDX-License-Identifier: GPL-3.0-or-later
 * Original ToxiScope process bridge to the separately obtained VEGA engine.
 * See THIRD_PARTY_NOTICES.md. No VEGA binary or model is redistributed here.
 */
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.*;
import insilico.core.ad.item.iADIndex;
import insilico.core.model.InsilicoModel;
import insilico.core.model.InsilicoModelOutput;
import insilico.core.molecule.InsilicoMolecule;
import insilico.core.molecule.conversion.SmilesMolecule;

public final class VegaAmesRunner {
    private static String json(Object value) {
        if (value == null) return "null";
        if (value instanceof Boolean || value instanceof Number) return value.toString();
        if (value instanceof Map) {
            List<String> parts = new ArrayList<>();
            for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet())
                parts.add(json(entry.getKey().toString()) + ":" + json(entry.getValue()));
            return "{" + String.join(",", parts) + "}";
        }
        if (value.getClass().isArray()) return json(Arrays.asList((Object[]) value));
        if (value instanceof Iterable) {
            List<String> parts = new ArrayList<>();
            for (Object item : (Iterable<?>) value) parts.add(json(item));
            return "[" + String.join(",", parts) + "]";
        }
        StringBuilder out = new StringBuilder("\"");
        for (char c : value.toString().toCharArray()) {
            if (c == '"' || c == '\\') out.append('\\').append(c);
            else if (c < 32) out.append(String.format("\\u%04x", (int) c));
            else out.append(c);
        }
        return out.append('"').toString();
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 1 || !"MUTA_KNN".equals(args[0]))
            throw new IllegalArgumentException("Only the reviewed MUTA_KNN model is supported.");
        byte[] bytes = System.in.readNBytes(16385);
        String submitted = new String(bytes, StandardCharsets.UTF_8).trim();
        if (bytes.length > 16384 || submitted.isEmpty() || submitted.indexOf('\n') >= 0 || submitted.indexOf('\r') >= 0)
            throw new IOException("One bounded SMILES input is required.");
        long start = System.nanoTime();
        InsilicoModel model = new insilico.mutagenicity_knn.ismMutagenicityKnn();
        InsilicoMolecule molecule = SmilesMolecule.Convert(submitted);
        InsilicoModelOutput result = model.Execute(molecule);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("model_key", model.getInfo().getKey());
        out.put("model_name", model.getInfo().getName());
        out.put("model_version", model.getInfo().getVersion());
        out.put("status_code", result.getStatus());
        out.put("assessment", result.getAssessment());
        out.put("submitted_smiles", submitted);
        out.put("engine_smiles", result.getMoleculeSMILES());
        out.put("result_names", model.GetResultsName());
        out.put("results", result.getResults());
        out.put("experimental", result.getExperimentalFormatted());
        out.put("error", result.getErrMessage());
        out.put("adi", result.getADI() == null ? null : result.getADI().GetIndexValueFormatted());
        out.put("ad_names", model.GetADItemsName());
        List<String> indices = new ArrayList<>();
        if (result.getADIndex() != null)
            for (iADIndex item : result.getADIndex()) indices.add(item.GetIndexValueFormatted());
        out.put("ad_indices", indices);
        List<String> warnings = new ArrayList<>();
        for (int i = 0; i < molecule.GetWarnings().GetSize(); i++) warnings.add(molecule.GetWarnings().GetMessages(i));
        out.put("warnings", warnings);
        List<String> errors = new ArrayList<>();
        for (int i = 0; i < molecule.GetErrors().GetSize(); i++) errors.add(molecule.GetErrors().GetMessages(i));
        out.put("molecule_errors", errors);
        out.put("elapsed_seconds", (System.nanoTime() - start) / 1e9);
        System.out.println("TOXISCOPE_QSAR_JSON:" + json(out));
    }
}
