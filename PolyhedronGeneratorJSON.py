import adsk.core, adsk.fusion, adsk.cam, traceback
import json
import os
import pathlib

# Keep handlers alive
handlers = []

# Unique IDs so this can live beside the original add-in
CMD_ID = "PolyhedronGeneratorJSONButtonDefId"
CMD_NAME = "Polyhedron Generator JSON"
CMD_DESC = "Create a polyhedron from local JSON files."

MANIFEST_FILENAME = "shapes_manifest_clean.json"
JSON_FOLDERNAME = "shapes_json"


def addon_dir() -> str:
    return os.path.dirname(os.path.realpath(__file__))


def manifest_path() -> str:
    return os.path.join(addon_dir(), MANIFEST_FILENAME)


def shapes_json_dir() -> str:
    return os.path.join(addon_dir(), JSON_FOLDERNAME)


def load_manifest(ui) -> dict:
    path = manifest_path()
    if not os.path.exists(path):
        ui.messageBox(
            "Missing manifest file:\n\n"
            f"{path}\n\n"
            "Expected a cleaned local manifest JSON."
        )
        return {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        ui.messageBox("Failed to read manifest:\n{}".format(traceback.format_exc()))
        return {}


def load_shape_json(ui, json_filename: str) -> dict:
    path = os.path.join(shapes_json_dir(), json_filename)

    if not os.path.exists(path):
        ui.messageBox(f"Shape JSON not found:\n{path}")
        return {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        ui.messageBox("Failed to read shape JSON:\n{}".format(traceback.format_exc()))
        return {}


def get_categories(manifest: dict):
    categories = list((manifest.get("categories") or {}).keys())
    categories.sort(key=lambda s: s.lower())
    return categories


def get_shapes_for_category(manifest: dict, category: str):
    shapes = (manifest.get("categories") or {}).get(category, [])
    return sorted(shapes, key=lambda x: (x.get("name") or "").lower())


def populate_shapes_dropdown(dropdown_input, manifest: dict, category: str):
    items = dropdown_input.listItems
    items.clear()

    shapes = get_shapes_for_category(manifest, category)
    for i, shape in enumerate(shapes):
        display_name = shape.get("name") or shape.get("json_file") or "Unnamed Shape"
        items.add(display_name, i == 0, "")


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface

        cmd_defs = ui.commandDefinitions

        # Remove stale definition if present
        existing = cmd_defs.itemById(CMD_ID)
        if existing:
            existing.deleteMe()

        button = cmd_defs.addButtonDefinition(
            CMD_ID,
            CMD_NAME,
            CMD_DESC,
            "./resources"
        )

        on_created = PolyCommandCreatedEventHandler()
        button.commandCreated.add(on_created)
        handlers.append(on_created)

        addins_panel = ui.allToolbarPanels.itemById("SolidCreatePanel")
        addins_panel.controls.addCommand(button)

    except:
        if ui:
            ui.messageBox("Failed:\n{}".format(traceback.format_exc()))


def stop(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface

        cmd_def = ui.commandDefinitions.itemById(CMD_ID)
        if cmd_def:
            cmd_def.deleteMe()

        addins_panel = ui.allToolbarPanels.itemById("SolidCreatePanel")
        cntrl = addins_panel.controls.itemById(CMD_ID)
        if cntrl:
            cntrl.deleteMe()

    except:
        if ui:
            ui.messageBox("Failed:\n{}".format(traceback.format_exc()))


class PolyCommandCreatedEventHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        ui = None
        try:
            app = adsk.core.Application.get()
            ui = app.userInterface

            event_args = adsk.core.CommandCreatedEventArgs.cast(args)
            cmd = event_args.command
            inputs = cmd.commandInputs

            manifest = load_manifest(ui)
            categories = get_categories(manifest)

            if not categories:
                inputs.addTextBoxCommandInput(
                    "note",
                    "Note",
                    "No categories found in the local manifest.",
                    4,
                    True
                )
                return

            # Category dropdown
            group_input = inputs.addDropDownCommandInput("polygroup", "Polyhedron Group", 1)
            group_items = group_input.listItems
            for i, category in enumerate(categories):
                group_items.add(category, i == 0, "")

            # Shape dropdown
            shape_input = inputs.addDropDownCommandInput("solid_select", "Select Polyhedron", 1)
            populate_shapes_dropdown(shape_input, manifest, categories[0])

            # Optional direct file path override
            file_checkbox = inputs.addBoolValueInput("filecheck", "Load from JSON file path", True)
            file_checkbox.value = False

            file_input = inputs.addStringValueInput("json_file", "JSON File", "")
            file_input.isVisible = False

            inputs.addTextBoxCommandInput(
                "text",
                "Note",
                "Loads polyhedra from local JSON files.\n\n"
                f"Manifest: {MANIFEST_FILENAME}\n"
                f"Shapes folder: {JSON_FOLDERNAME}/",
                5,
                True
            )

            on_execute = PolyCommandExecuteHandler(manifest)
            cmd.execute.add(on_execute)
            handlers.append(on_execute)

            on_input_changed = PolyCommandInputChangedHandler(manifest)
            cmd.inputChanged.add(on_input_changed)
            handlers.append(on_input_changed)

        except:
            if ui:
                ui.messageBox("Failed:\n{}".format(traceback.format_exc()))


class PolyCommandInputChangedHandler(adsk.core.InputChangedEventHandler):
    def __init__(self, manifest: dict):
        super().__init__()
        self.manifest = manifest

    def notify(self, args):
        ui = None
        try:
            app = adsk.core.Application.get()
            ui = app.userInterface

            event_args = adsk.core.InputChangedEventArgs.cast(args)
            changed_input = event_args.input
            inputs = event_args.firingEvent.sender.commandInputs

            if changed_input.id == "filecheck":
                use_file = changed_input.value
                inputs.itemById("json_file").isVisible = use_file
                inputs.itemById("polygroup").isVisible = not use_file
                inputs.itemById("solid_select").isVisible = not use_file

            elif changed_input.id == "polygroup":
                selected_category = changed_input.selectedItem.name
                shape_input = inputs.itemById("solid_select")
                populate_shapes_dropdown(shape_input, self.manifest, selected_category)

        except:
            if ui:
                ui.messageBox("Failed:\n{}".format(traceback.format_exc()))


class PolyCommandExecuteHandler(adsk.core.CommandEventHandler):
    def __init__(self, manifest: dict):
        super().__init__()
        self.manifest = manifest

    def notify(self, args):
        ui = None
        try:
            app = adsk.core.Application.get()
            ui = app.userInterface

            event_args = adsk.core.CommandEventArgs.cast(args)
            inputs = event_args.command.commandInputs

            use_file = inputs.itemById("filecheck").value

            if use_file:
                json_path = (inputs.itemById("json_file").value or "").strip()
                if not json_path:
                    ui.messageBox("Please enter a JSON file path.")
                    return

                if not os.path.isabs(json_path):
                    json_path = os.path.join(addon_dir(), json_path)

                if not os.path.exists(json_path):
                    ui.messageBox(f"JSON file not found:\n{json_path}")
                    return

                with open(json_path, "r", encoding="utf-8") as f:
                    shape = json.load(f)

            else:
                category = inputs.itemById("polygroup").selectedItem.name
                shape_name = inputs.itemById("solid_select").selectedItem.name

                shape_record = None
                for item in get_shapes_for_category(self.manifest, category):
                    if (item.get("name") or "") == shape_name:
                        shape_record = item
                        break

                if not shape_record:
                    ui.messageBox("Selected shape was not found in the manifest.")
                    return

                json_file = shape_record.get("json_file")
                if not json_file:
                    ui.messageBox("Manifest entry is missing json_file.")
                    return

                shape = load_shape_json(ui, json_file)

            if not shape:
                return

            poly_name = shape.get("name") or "Polyhedron"
            vertices = shape.get("vertices") or []
            faces = shape.get("faces") or []

            if not vertices or not faces:
                ui.messageBox(f"Shape JSON is missing vertices or faces:\n{poly_name}")
                return

            build_polyhedron(app, poly_name, vertices, faces)

        except:
            if ui:
                ui.messageBox("Failed:\n{}".format(traceback.format_exc()))


def build_polyhedron(app, poly_name, vertices, faces):
    product = app.activeProduct
    design = adsk.fusion.Design.cast(product)
    root_comp = design.rootComponent

    all_occs = root_comp.occurrences
    transform = adsk.core.Matrix3D.create()

    timeline = design.timeline
    timeline_start = timeline.markerPosition

    occ = all_occs.addNewComponent(transform)
    sub_comp = occ.component
    sub_comp.name = poly_name

    sketches = sub_comp.sketches
    xy_plane = root_comp.xYConstructionPlane

    surfaces = adsk.core.ObjectCollection.create()
    patches = sub_comp.features.patchFeatures

    for face in faces:
        sketch = sketches.add(xy_plane)
        lines = sketch.sketchCurves.sketchLines
        profiles_collection = adsk.core.ObjectCollection.create()

        idxs = [int(i) for i in face]

        for i in range(len(idxs)):
            idx1 = idxs[i]
            idx2 = idxs[i - 1]

            if idx1 < 0 or idx1 >= len(vertices) or idx2 < 0 or idx2 >= len(vertices):
                raise ValueError(
                    f"Face references vertex out of range: {idx1}, {idx2} "
                    f"(len(vertices)={len(vertices)})"
                )

            p1 = vertices[idx1]
            p2 = vertices[idx2]

            lines.addByTwoPoints(
                adsk.core.Point3D.create(float(p1[0]), float(p1[1]), float(p1[2])),
                adsk.core.Point3D.create(float(p2[0]), float(p2[1]), float(p2[2]))
            )

        for profile in sketch.profiles:
            profiles_collection.add(profile)

        patch_input = patches.createInput(
            profiles_collection,
            adsk.fusion.FeatureOperations.NewBodyFeatureOperation
        )
        patch_feature = patches.add(patch_input)
        patch_feature.bodies.item(0).isLightBulbOn = False
        surfaces.add(patch_feature.bodies[0])

    bfill = sub_comp.features.boundaryFillFeatures
    bfill_input = bfill.createInput(
        surfaces,
        adsk.fusion.FeatureOperations.NewBodyFeatureOperation
    )

    for cell in bfill_input.bRepCells:
        cell.isSelected = True

    bfill.add(bfill_input)

    timeline_end = timeline.markerPosition
    design.timeline.timelineGroups.add(timeline_start, timeline_end - 1)