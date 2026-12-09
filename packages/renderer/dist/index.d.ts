/** Pure, browser-safe SVG rendering of kicad-scene-library-object/1.
 * Geometry is authoritative; SVG is a derived preview, not a DRC engine.
 */
export type Point = [number, number];
export type NativeNode = [string, ...unknown[]];
export interface Pin {
    number: string;
    name: string;
    electrical_type: string;
    style: string;
    at: number[];
    length_mm: number;
    hidden: boolean;
    attributes: NativeNode[];
}
export interface Pad {
    number: string;
    type: string;
    shape: string;
    at: number[];
    size_mm: number[];
    layers: string[];
    drill: unknown[];
    geometry_options: NativeNode[];
}
export interface Group {
    unit: number;
    style: number;
    pins: Pin[];
    graphics: NativeNode[];
}
export interface LibraryObject {
    schema: 'kicad-scene-library-object/1';
    kind: 'symbol' | 'footprint';
    id: string;
    name: string;
    geometry: {
        groups?: Group[];
        pads?: Pad[];
        properties?: NativeNode[];
        attributes?: NativeNode[];
        graphics?: NativeNode[];
    };
    metadata?: {
        unit_count?: number;
        body_styles?: number[];
    };
}
export interface RenderOptions {
    theme?: 'light' | 'dark';
    unit?: number;
    style?: number;
    layers?: string[];
    showFields?: boolean;
    showHidden?: boolean;
    showPinNames?: boolean;
    showPinNumbers?: boolean;
    showPadNumbers?: boolean;
    showDrills?: boolean;
    highlight?: string[];
    padding?: number;
}
export interface SymbolMeasure {
    kind: "body" | "pin" | "text";
    pin?: string;
    bounds: [number, number, number, number];
    text?: string;
}
export interface RenderResult {
    svg: string;
    warnings: string[];
    bounds: [number, number, number, number];
}
/** Conservative geometry for authoring diagnostics, not exact KiCad font metrics. */
export declare function measureSymbolGeometry(object: LibraryObject, options?: RenderOptions): {
    items: SymbolMeasure[];
    warnings: string[];
};
/** No DOM, network, external fonts, native parsing or dependencies. */
export declare function renderLibraryObject(object: LibraryObject, options?: RenderOptions): RenderResult;
export interface ScenePrimitive {
    t: string;
    a?: Point;
    b?: Point;
    pts?: Point[];
    w?: number;
    c?: boolean;
}
export interface SceneItem {
    uid: string;
    kind: string;
    box: [number, number, number, number];
    layer?: string;
    prims?: ScenePrimitive[];
    meta?: Record<string, any>;
    net?: string;
    hidden?: boolean;
    text?: string;
    size?: number;
    angle?: number;
}
export interface SceneSnapshot {
    schema: string;
    project: string;
    errors?: string[];
    docs: {
        name: string;
        kind: string;
        items: SceneItem[];
    }[];
}
export interface SceneRenderOptions extends RenderOptions {
    document?: string;
}
export declare function renderScene(scene: SceneSnapshot, options?: SceneRenderOptions): RenderResult;
