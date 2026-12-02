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
export interface RenderResult {
    svg: string;
    warnings: string[];
    bounds: [number, number, number, number];
}
/** No DOM, network, external fonts, native parsing or dependencies. */
export declare function renderLibraryObject(object: LibraryObject, options?: RenderOptions): RenderResult;
