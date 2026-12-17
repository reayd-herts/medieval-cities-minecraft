\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{style}[2026/05/24 Custom style for GDO751 Project Proposal]

\LoadClass[a4paper,11pt]{article}

%%% ==============================
%%% USER VARIABLES (Overridable)
%%% ==============================

\newcommand{\watermarkopacity}{0.2}
\newcommand{\DocName}{Untitled Document}
\newcommand{\AuthorName}{David Reay}
\newcommand{\AuthorEmail}{dr323090@falmouth.ac.uk}
\newcommand{\ModuleCode}{GDO751}
\newcommand{\ModuleTitle}{Reflection}
\newcommand{\GameTitle}{}
\newcommand{\SubmissionYear}{2026}
\newcommand{\StudentId}{DR323090}
\newcommand{\Semester}{Autumn}

%%% Use these in headers, footers, or anywhere else:
\newcommand{\footerline}{\tiny\color{brandSecondary} \AuthorName~--~\DocName~(\ModuleCode~\SubmissionYear) \\
\footnotesize\color{brandSecondary}\thepage}

%%% PAGE DIMENSIONS
\RequirePackage[a4paper,margin=2.5cm]{geometry}
\renewcommand\textfraction{.1}

%%% FONTS & SPACING — using local Roboto font
\RequirePackage{fontspec}
% \setmainfont[
%     Path = ../IGO741_Indie_Game_Startup/assets/fonts/Roboto/static/,
%     UprightFont = *-Thin.ttf,
%     BoldFont = *-Light.ttf,
%     ItalicFont = *-ThinItalic.ttf,
%     BoldItalicFont = *-BoldItalic.ttf
% ]{Roboto}
% \setsansfont[
%     Path = ../IGO741_Indie_Game_Startup/assets/fonts/Roboto/static/,
%     UprightFont = *-Thin.ttf,
%     BoldFont = *-Light.ttf,
%     ItalicFont = *-ThinItalic.ttf,
%     BoldItalicFont = *-BoldItalic.ttf
% ]{Roboto}
% %%% CUSTOM FONT — Roboto Condensed Bold
% \newfontfamily\robotoCondensedBold[
%     Path = ../IGO741_Indie_Game_Startup/assets/fonts/Roboto/static/,
%     UprightFont = *_Condensed-Bold.ttf
% ]{Roboto}

%%% LANGUAGE & SPACING
\RequirePackage[english]{babel}
\RequirePackage{setspace}
\setstretch{1.15}
\setlength{\parskip}{6pt}
\setlength{\parindent}{0pt}

%%% GRAPHICS & LAYOUT
\RequirePackage{graphicx}

% Define one or more image search paths (relative or absolute)
\graphicspath{{../assets/images/}{../assets/images/figures/}{../assets/images/concept_art/}}

\RequirePackage{graphicx}
\RequirePackage{pdflscape}
\RequirePackage{float}
\RequirePackage{pbox}
\RequirePackage{booktabs}
\RequirePackage{multirow}
\RequirePackage{tabularx}
\RequirePackage{colortbl}
\RequirePackage{paracol}
\RequirePackage{tikz}
\RequirePackage{subcaption}

%%% BRAND COLOURS
\RequirePackage{xcolor}
\definecolor{brandPrimary}{HTML}{000000}
\definecolor{brandSecondary}{HTML}{333333}
\definecolor{brandAccent}{HTML}{555555}
\definecolor{brandDarkGrey}{HTML}{111111}
\definecolor{brandGrey}{HTML}{DDDDDD}
\definecolor{brandGreyLight}{HTML}{F5F5F5}
\definecolor{brandGreyMid}{HTML}{999999}

%%% HEADERS & FOOTERS
\RequirePackage{lastpage}
\RequirePackage{fancyhdr}
\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0pt} % no line in header
\renewcommand{\footrulewidth}{0pt} % no line in footer
\cfoot{\footerline}

%%% OTHER PACKAGES
\RequirePackage{eurosym}
\RequirePackage{glossaries}
\RequirePackage{datenumber}
\RequirePackage{pgfgantt}
\RequirePackage[font=small,labelfont=bf]{caption}
\RequirePackage{titlesec}
\RequirePackage{eso-pic}
\RequirePackage{subcaption}

\usetikzlibrary{shapes.geometric}

%%% HEADING STYLE — Auto Uppercase
\titleformat{\section}
  {\normalfont\sffamily\Huge\color{brandPrimary}}
  {\thesection}{1em}{}
\titleformat{\subsection}
  {\normalfont\sffamily\Large\color{brandDarkGrey}}
  {\thesection}{1em}{}
\titleformat{\subsubsection}
  {\normalfont\sffamily\color{brandAccent}}
  {\thesection}{1em}{}
\titlespacing*{\subsubsection}{0pt}{0.4em}{0.3em}

%%% TABLE HEADER MACRO
\newcommand{\brandHeaderRow}{\rowcolor{brandPrimary!20}}

\setcounter{secnumdepth}{0} % removes numbers in doc
\setcounter{tocdepth}{3}    % still include sections/subsections in TOC

\RequirePackage{tocloft}
\RequirePackage{xltabular}
%
%%%% TABLE OF CONTENTS TITLE STYLE
% Font and colour of the TOC heading
\renewcommand{\cfttoctitlefont}{\normalfont\sffamily\Huge\color{brandPrimary}}

% Vertical spacing before and after the title
\setlength{\cftbeforetoctitleskip}{-1em}  % moves it up
\setlength{\cftaftertoctitleskip}{1.5em}  % spacing below title

% Numbers/letters for appendix entries with proper spacing
\renewcommand{\cftsecpresnum}{}
%\cftsetindents{section}{0em}{3.5em}
%\cftsetindents{subsection}{3.5em}{4em}

% Change font style of TOC entries
%\renewcommand{\cftsecfont}{\sffamily\bfseries\color{brandSecondary}}
%\renewcommand{\cftsubsecfont}{\sffamily\color{brandSecondary}}
%\renewcommand{\cftsubsubsecfont}{\sffamily\color{brandSecondary}}

%% Change font for page numbers
%\renewcommand{\cftsecpagefont}{\sffamily\color{brandSecondary}}
%\renewcommand{\cftsubsecpagefont}{\sffamily\color{brandSecondary}}
%\renewcommand{\cftsubsubsecpagefont}{\sffamily\color{brandSecondary}}

% Add extra spacing between entries
\setlength{\cftbeforesecskip}{0.5em}
\setlength{\cftbeforesubsecskip}{0.25em}

% Use dotted leaders for TOC entries
\renewcommand{\cftsecleader}{\cftdotfill{\cftdotsep}}
\renewcommand{\cftsubsecleader}{\cftdotfill{\cftdotsep}}
\renewcommand{\cftsubsubsecleader}{\cftdotfill{\cftdotsep}}

% Define custom big sizes
\newcommand{\VeryHuge}{\fontsize{38}{40}\selectfont}
\newcommand{\SuperHuge}{\fontsize{52}{54}\selectfont}
\newcommand{\MegaHuge}{\fontsize{60}{66}\selectfont}

% \newcommand{\condensedtitle}[1]{{\robotoCondensedBold #1}}
\newcommand{\condensedtitle}[1]{{#1}}

%%% ==================================================================
%%% BIBLIOGRAPHY — Use APA (Harvard author-date)
%%% ==================================================================

% Load biblatex APA style LAST, after all other packages
\RequirePackage[style=apa,backend=biber,natbib=false]{biblatex}

% Hyperref must load AFTER biblatex
\RequirePackage{hyperref}

% No coloured links, no boxes around citations
\hypersetup{
    colorlinks=false,
    pdfborder={0 0 0}
}

% Bibliography spacing
\setlength{\bibitemsep}{1\baselineskip}
\setlength{\bibhang}{1.0em}
%\setlength{\bibparsep}{6pt}
\renewcommand*{\bibfont}{\scriptsize}

\endinput
