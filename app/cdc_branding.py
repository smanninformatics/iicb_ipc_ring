"""CDC Template Package 5 (TP5) branding: top header and footer.

Adapted from the TP5 "App Template - Top Navigation Variation":
https://www.cdc.gov/TemplatePackage/5.0/gallery/apptemplate/topnav.html
(static.prototype.cdc.gov serves the same gallery). Assets load from
www.cdc.gov so CDC template updates are picked up automatically.

Changes from the gallery markup, deliberately:
- No CDC site-search box, no "skip to search" link, no top/mobile nav bars
  (single-page app; placeholder nav links removed).
- The app title is a heading (h1), not a placeholder link; no subtitle.
- Template's bootstrap.bundle.min.js is NOT loaded: Shiny already loads
  Bootstrap 5.3 JS, and a second copy double-toggles every collapse.
- role="region" added to the gov banner and footer submenus so their
  aria-label / aria-labelledby names are exposed (a plain div ignores them).
- TP5 marks the gov banner and footer submenus aria-hidden="true" and never
  clears it when they expand (hiding expanded links from screen readers);
  CDC_FIX_JS removes that attribute (collapsed panels are display:none anyway).
"""
from htmltools import HTML, Tag, tags
from shiny import ui as core_ui

TP5 = "https://www.cdc.gov/TemplatePackage/5.0"


def header_html(title: str) -> str:
    return f'''<div id="skipmenu">
<a class="usa-skipnav" href="#content">Skip directly to site content</a>
</div>
<header class="container cdc-header cdc-header--apptemplate noindex" role="banner">
	<div class="cdc-page-banner container noindex">
		<div class="cdc-site-gov-notice noindex noprint" role="region" aria-label="Official website of the United States government">
			<div class="cdc-page-offset">
				<div class="cdc-site-gov-notice__header">
					<div>
						<img aria-hidden="true" class="usa-banner__header-flag" src="{TP5}/img/uswds/us_flag_small.png" alt="" width="16" height="11">
						<span>An official website of the United States government</span>
					</div>
					<span>
						<a data-bs-toggle="collapse" href="#gov-notice" role="button" aria-expanded="false" aria-controls="gov-notice">
							Here's how you know
							<span class="cdc-fa-angle-down" aria-hidden="true"></span>
						</a>
					</span>
				</div>
				<div class="collapse" id="gov-notice">
					<div class="row">
						<div class="col-12 col-lg-6">
							<img src="{TP5}/img/uswds/icon-dot-gov.svg" alt="" aria-hidden="true">
							<div>
								<b>Official websites use .gov</b>
								<p>A <b>.gov</b> website belongs to an official government organization in the United States.</p>
							</div>
						</div>
						<div class="col-12 col-lg-6">
							<img src="{TP5}/img/uswds/icon-https.svg" alt="" aria-hidden="true">
							<div>
								<strong>Secure .gov websites use HTTPS</strong>
								<p>A <strong>lock</strong> ( <i class="cdc-icon-lock-01" aria-hidden="true"></i> ) or <strong>https://</strong> means you've safely connected to the .gov website. Share sensitive information only on official, secure websites.</p>
							</div>
						</div>
					</div>
				</div>
			</div>
		</div>
	</div>
	<div class="cdc-header__desktop">
		<div class="cdc-page-offset">
			<div class="cdc-header__cdc-logo">
				<a href="https://www.cdc.gov">
					<img src="{TP5}/img/logo/logo-notext.svg" alt="Centers for Disease Control and Prevention. CDC twenty four seven. Saving Lives, Protecting People" />
				</a>
			</div>
			<div class="cdc-header__body">
				<div class="cdc-header__title">
					<h1 class="cdc-header__title-link cdc-app-title">{title}</h1>
				</div>
				<div class="cdc-header__components"></div>
			</div>
		</div>
	</div>
	<div class="cdc-header-mobile">
		<div class="cdc-header-mobile__top">
			<a href="https://www.cdc.gov">
				<img src="{TP5}/img/logo/logo-notext.svg" class="cdc-logo-mobile" alt="Centers for Disease Control and Prevention. CDC twenty four seven. Saving Lives, Protecting People" />
			</a>
		</div>
		<div class="cdc-header-mobile__title" role="heading" aria-level="1">
			<div><span class="cdc-app-title">{title}</span></div>
		</div>
	</div>
</header>'''


FOOTER_HTML = '''<footer class="container cdc-footer noindex" role="contentinfo">
	
<section class="cdc-footer__desktop">
<nav class="cdc-footer__nav" id="cdc-footer-nav">
	<div class="row cdc-footer__inner">
		<div class="col">
			<a id="contactUs-btn" class="cdc-footer__nav-link" data-bs-toggle="collapse" href="#contactUs" role="button" aria-expanded="false" aria-controls="contactUs">
				Contact Us <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__subnav collapse" role="region" id="contactUs" data-bs-parent="#cdc-footer-nav" aria-labelledby="contactUs-btn" tabindex="-1">
				<div class="cdc-footer__subnav-inner">
					<a class="cdc-footer__nav-heading" href="https://www.cdc.gov/cdc-info/index.html">Contact Us <span class="cdc-fa-angle-right"></span></a>
					<ul>
						<li><a class="cdc-footer__subnav-link" href="tel:800-232-4636">Call 800-232-4636</a></li>
						<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/cdc-info/index.html">Contact CDC</a></li>
					</ul>
				</div>
			</div>

			<a id="aboutCDC-btn" class="cdc-footer__nav-link" data-bs-toggle="collapse" href="#aboutCDC" role="button" aria-expanded="false" aria-controls="aboutCDC">
				About CDC <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__subnav collapse" role="region" id="aboutCDC" data-bs-parent="#cdc-footer-nav" aria-labelledby="aboutCDC-btn" tabindex="-1">
				<div class="cdc-footer__subnav-inner">
					<a class="cdc-footer__nav-heading" href="https://www.cdc.gov/about/">About CDC <span class="cdc-fa-angle-right"></span></a>
					<ul>
						<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/media/">Pressroom</a></li>
						<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/about/organization/">Organization</a></li>
						<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/budget/">Budget &amp; Funding</a></li>
						<li><a class="cdc-footer__subnav-link" href="https://jobs.cdc.gov/index.html">Careers &amp; Jobs</a></li>
					</ul>
				</div>
			</div>

			<a id="policies-btn" class="cdc-footer__nav-link" data-bs-toggle="collapse" href="#policies" role="button" aria-expanded="false" aria-controls="policies">
				Policies <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__subnav collapse" role="region" id="policies" data-bs-parent="#cdc-footer-nav" aria-labelledby="policies-btn" tabindex="-1">
				<div class="cdc-footer__subnav-inner">
					<div class="row">
						<div class="col-lg-3">
							<ul>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/accessibility.html">Accessibility</a></li>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/Other/disclaimer.html#exit-notification">External Links</a></li>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/privacy.html">Privacy</a></li>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/Other/policies.html">Web Policies</a></li>
							</ul>
						</div>
						<div class="col-lg-3">
							<ul>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/foia/">FOIA</a></li>
								<li><a class="cdc-footer__subnav-link" href="https://oig.hhs.gov/">OIG</a></li>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/oeeo/no-fear-act/">No Fear Act</a></li>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/nondiscrimination.html">Nondiscrimination</a></li>
								<li><a class="cdc-footer__subnav-link" href="https://www.hhs.gov/vulnerability-disclosure-policy/index.html">Vulnerability Disclosure Policy</a></li>
							</ul>
						</div>
					</div>
				</div>
			</div>

			<a id="languages-btn" class="cdc-footer__nav-link" data-bs-toggle="collapse" href="#languages" role="button" aria-expanded="false" aria-controls="languages">
				Languages <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__subnav collapse" role="region" id="languages" data-bs-parent="#cdc-footer-nav" aria-labelledby="languages-btn" tabindex="-1">
				<div class="cdc-footer__subnav-inner">
					<div class="row">
						<div class="col-lg-2">
							<a href="https://www.cdc.gov/other/other-languages/index.html" class="cdc-footer__nav-heading">Languages</a>
							<ul>
								<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/spanish/">Español</a></li>
							</ul>
						</div>
						<div class="col-lg-10">
							<a href="https://www.cdc.gov/other/language-assistance.html" class="cdc-footer__nav-heading">Language Assistance</a>
							<div class="row">
								<div class="col-lg-3">
									<ul>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Spanish">Español</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Chinese">繁體中文</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Vietnamese">Tiếng Việt</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Korean">한국어</a></li>
									</ul>
								</div>
								<div class="col-lg-3">
									<ul>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Tagalog">Tagalog</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Russian">Русский</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Arabic">العربية</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Haitian">Kreyòl Ayisyen</a></li>
									</ul>
								</div>
								<div class="col-lg-3">
									<ul>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#French">Français</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Polish">Polski</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Portuguese">Português</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Italian">Italiano</a></li>
									</ul>
								</div>
								<div class="col-lg-3">
									<ul>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#German">Deutsch</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Japanese">日本語</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#Farsi">فارسی</a></li>
										<li><a class="cdc-footer__subnav-link" href="https://www.cdc.gov/other/language-assistance.html#English">English</a></li>
									</ul>
								</div>
							</div>
						</div>
					</div>
				</div>
			</div>

			<a id="archive-btn" class="cdc-footer__nav-link" data-bs-toggle="collapse" href="#archive" role="button" aria-expanded="false" aria-controls="archive">
				Archive <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__subnav collapse" role="region" id="archive" data-bs-parent="#cdc-footer-nav" aria-labelledby="archive-btn" tabindex="-1">
				<div class="cdc-footer__subnav-inner">
					<ul>
						<li><a class="cdc-footer__subnav-link" href="https://archive.cdc.gov/">CDC Archive</a></li>
						<li><a class="cdc-footer__subnav-link" href="https://stacks.cdc.gov/">Public Health Publications</a></li>
					</ul>
				</div>
			</div>
		</div>
	</div>
</nav>
</section>


<section class="cdc-footer__mobile">
<nav class="cdc-footer__nav">
	<div class="row cdc-footer__inner">
		<div class="col">
			<a class="cdc-footer__heading" data-bs-toggle="collapse" href="#mobile-footer-contactUs" role="button" aria-expanded="false" aria-controls="mobile-footer-contactUs">
				Contact Us <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__group col offset-lg-1 collapse" id="mobile-footer-contactUs">
				<a href="https://www.cdc.gov/cdc-info/index.html" class="cdc-footer__nav-heading">Contact Us</a> <span class="cdc-fa-angle-right"></span>
				<ul>
					<li><a href="tel:800-232-4636">Call 800-232-4636</a></li>
					<li><a href="https://www.cdc.gov/cdc-info/index.html">Contact CDC</a></li>
				</ul>
			</div>

			<a class="cdc-footer__heading" data-bs-toggle="collapse" href="#mobile-footer-aboutCDC" role="button" aria-expanded="false" aria-controls="mobile-footer-aboutCDC">
				About CDC <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__group col offset-lg-1 collapse" id="mobile-footer-aboutCDC">
				<ul>
					<li><a href="https://www.cdc.gov/media/">Pressroom</a></li>
					<li><a href="https://www.cdc.gov/about/organization/">Organization</a></li>
					<li><a href="https://www.cdc.gov/budget/">Budget &amp; Funding</a></li>
					<li><a href="https://jobs.cdc.gov/index.html">Careers &amp; Jobs</a></li>
					<li><a href="https://www.cdc.gov/about/">About CDC</a></li>
				</ul>
			</div>

			<a class="cdc-footer__heading" data-bs-toggle="collapse" href="#mobile-footer-policies" role="button" aria-expanded="false" aria-controls="mobile-footer-policies">
				Policies <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__group col offset-lg-1 collapse" id="mobile-footer-policies" data-bs-parent="#cdc-footer-nav">
				<ul>
					<li><a href="https://www.cdc.gov/other/accessibility.html">Accessibility</a></li>
					<li><a href="https://www.cdc.gov/Other/disclaimer.html#exit-notification">External Links</a></li>
					<li><a href="https://www.cdc.gov/other/privacy.html">Privacy</a></li>
					<li><a href="https://www.cdc.gov/Other/policies.html">Web Policies</a></li>
				</ul>
				<ul>
					<li><a href="https://www.cdc.gov/foia/">FOIA</a></li>
					<li><a href="https://oig.hhs.gov/">OIG</a></li>
					<li><a href="https://www.cdc.gov/oeeo/no-fear-act/">No Fear Act</a></li>
					<li><a href="https://www.cdc.gov/other/nondiscrimination.html">Nondiscrimination</a></li>
					<li><a href="https://www.hhs.gov/vulnerability-disclosure-policy/index.html">Vulnerability Disclosure Policy</a></li>
				</ul>
			</div>

			<a class="cdc-footer__heading" data-bs-toggle="collapse" href="#mobile-footer-languages" role="button" aria-expanded="false" aria-controls="mobile-footer-languages">
				Languages <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__group col offset-lg-1 collapse" id="mobile-footer-languages" data-bs-parent="#cdc-footer-nav">
				<p class="cdc-footer__nav-heading">Languages <span class="cdc-fa-angle-right"></span></p>
				<ul>
					<li><a href="https://www.cdc.gov/spanish/">Español</a></li>
				</ul>
				<p class="cdc-footer__nav-heading">Language Assistance <span class="cdc-fa-angle-right"></span></p>
				<ul>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Spanish">Español</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Chinese">繁體中文</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Vietnamese">Tiếng Việt</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Korean">한국어</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Tagalog">Tagalog</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Russian">Русский</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Arabic">العربية</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Haitian">Kreyòl Ayisyen</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#French">Français</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Polish">Polski</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Portuguese">Português</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Italian">Italiano</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#German">Deutsch</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Japanese">日本語</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#Farsi">فارسی</a></li>
					<li><a href="https://www.cdc.gov/other/language-assistance.html#English">English</a></li>
				</ul>
			</div>

			<a class="cdc-footer__heading" data-bs-toggle="collapse" href="#mobile-footer-archive" role="button" aria-expanded="false" aria-controls="mobile-footer-archive">
				Archive <span class="cdc-fa-angle-down"></span>
			</a>
			<div class="cdc-footer__group col offset-lg-1 collapse" id="mobile-footer-archive">
				<ul>
					<li><a href="https://archive.cdc.gov/">CDC Archive</a></li>
					<li><a href="https://stacks.cdc.gov/">Public Health Publications</a></li>
				</ul>
			</div>
		</div>
	</div>
</nav>
</section>
<div class="cdc-footer__body">
<div class="row cdc-footer__inner">
	<div class="col-lg-3 cdc-footer__body-logo">
		<a href="https://www.cdc.gov/">
			<img src="https://www.cdc.gov/TemplatePackage/5.0/img/logo/cdc-logo-tag-right.svg" alt="Centers for Disease Control and Prevention" />
		</a>
	</div>
	<div class="col-lg-7 cdc-footer__body-social">
		<div>
			<a href="https://www.facebook.com/CDC">
				<i role="img" aria-label="facebook icon" class="cdc-icon-facebook"></i>
			</a>
			<a href="https://twitter.com/CDCgov">
				<i role="img" aria-label="x icon" class="cdc-icon-twitter"></i>
			</a>
			<a href="https://www.instagram.com/CDCgov">
				<i role="img" aria-label="instagram icon" class="cdc-icon-instagram"></i>
			</a>
			<a href="https://www.linkedin.com/company/centers-for-disease-control-and-prevention">
				<i role="img" aria-label="linkedin icon" class="cdc-icon-linkedin"></i>
			</a>
		</div>
		<div>
			<a href="https://www.youtube.com/cdc">
				<i role="img" aria-label="youtube icon" class="cdc-icon-youtube"></i>
			</a>
			<a href="https://www.pinterest.com/cdcgov">
				<i role="img" aria-label="pinterest icon" class="cdc-icon-pinterest"></i>
			</a>
			<a href="https://www.snapchat.com/add/cdcgov">
				<i role="img" aria-label="snapchat icon" class="cdc-icon-snapchat"></i>
			</a>
			<a href="https://www.cdc.gov/rss">
				<i role="img" aria-label="rss icon" class="cdc-icon-rss"></i>
			</a>
		</div>
	</div>
</div>
</div>
<div class="cdc-footer__agency">
<div class="cdc-footer__inner">
	<a href="https://hhs.gov">HHS.gov</a>
	<a href="https://usa.gov">USA.gov</a>
</div>
</div>

</footer>'''

# The title is an <h1> instead of TP5's link; keep the link's look.
CDC_CSS = """
h1.cdc-app-title { font-size: inherit; font-weight: inherit; line-height: inherit;
                   margin: 0; color: inherit; }
"""

CDC_FIX_JS = """
document.addEventListener('DOMContentLoaded', function () {
  // TP5 sets aria-hidden="true" on the gov banner / footer submenus and never
  // clears it when they open. Collapsed panels are display:none (already
  // hidden from assistive tech), so drop the attribute whenever it appears.
  var sel = '.cdc-header .collapse, .cdc-footer .collapse';
  function unhide() {
    document.querySelectorAll(sel).forEach(function (el) {
      if (el.hasAttribute('aria-hidden')) el.removeAttribute('aria-hidden');
    });
  }
  unhide();
  new MutationObserver(unhide).observe(document.body, {
    subtree: true, attributes: true, attributeFilter: ['aria-hidden'] });
});
"""


def head_tags():
    """<head> additions: TP5 stylesheet (whole-page CDC theme) + fixes."""
    return (tags.link(rel="stylesheet", href=f"{TP5}/css/webapp.css"),
            tags.style(CDC_CSS), tags.script(CDC_FIX_JS))


def _content_target(body):
    """The element the skip link jumps to. Newer shiny (Connect) emits
    <main class="bslib-page-main">; shiny 1.6.x (Shinylive/Pyodide) has no
    <main> -- its content area is div.main inside a CardItem-wrapped sidebar
    layout, which gets role="main" so the page still has a main landmark."""
    for c in body.children:
        if isinstance(c, Tag) and c.name == "main":
            return c
    for i, c in enumerate(body.children):
        if hasattr(c, "resolve") and not isinstance(c, Tag):
            c = body.children[i] = c.resolve()          # CardItem -> Tag
        if isinstance(c, Tag) and "bslib-sidebar-layout" in str(c.attrs.get("class", "")):
            for m in c.children:
                if isinstance(m, Tag) and "main" in str(m.attrs.get("class", "")).split():
                    m.attrs["role"] = "main"
                    return m
    raise RuntimeError("cdc_branding: page content area not found")


def page_fn(*args, title=None, window_title=None, lang="en", **kwargs):
    """Express page function: Shiny's sidebar page wrapped in the CDC header
    and footer. The page's <main> becomes the skip-link target (#content)."""
    sidebars = [a for a in args if isinstance(a, core_ui.Sidebar)]
    rest = [a for a in args if not any(a is s for s in sidebars)]
    page = core_ui.page_sidebar(sidebars[0], *rest,
                                window_title=window_title or title,
                                lang=lang, fillable=False, **kwargs)
    body = next(c for c in page.children
                if isinstance(c, Tag) and c.name == "body")
    # Normal document flow (not a 100vh fill page) so header/footer stack.
    body.attrs["class"] = " ".join(
        c for c in str(body.attrs.get("class", "")).split()
        if c not in ("bslib-page-fill", "html-fill-container"))
    _content_target(body).attrs.update({"id": "content", "tabindex": "-1"})
    body.children.insert(0, HTML(header_html(title or "")))
    body.children.append(HTML(FOOTER_HTML))
    body.children.append(
        tags.script(src=f"{TP5}/js/modules/apptemplate.js"))
    return page
