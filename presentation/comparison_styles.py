"""Keep native Vega source-detail tooltips readable on narrow screens."""
import streamlit as st


def install_comparison_styles():
    # Vega positions its tooltip beside a mark. Long source references can make
    # that calculated left edge negative on a phone. Keep the original fields
    # and use a bounded, scrollable detail sheet at this breakpoint instead.
    st.html("""<style>
@media(max-width:640px){
  #vg-tooltip-element.vg-tooltip.visible{
    position:fixed!important;left:12px!important;right:12px!important;
    top:auto!important;bottom:16px!important;box-sizing:border-box;
    width:calc(100vw - 24px)!important;max-width:calc(100vw - 24px)!important;
    max-height:65vh;overflow:auto;pointer-events:auto;
  }
  #vg-tooltip-element.vg-tooltip.visible table{width:100%;table-layout:fixed;}
  #vg-tooltip-element.vg-tooltip.visible td{
    white-space:pre-wrap;overflow-wrap:anywhere;word-break:normal;vertical-align:top;
  }
  #vg-tooltip-element.vg-tooltip.visible td.key{width:34%;}
  #vg-tooltip-element.vg-tooltip.visible td.value{max-width:none!important;}
}
</style>""")
