<!doctype html>
<html <?php language_attributes(); ?>>
<head>
<meta charset="<?php bloginfo('charset'); ?>">
<meta name="viewport" content="width=device-width, initial-scale=1">
<?php wp_head(); ?>
</head>
<body <?php body_class(); ?>>
<?php wp_body_open(); ?>
<a class="skip" href="#main">Skip to content</a>
<?php if ($alert = ripple_alert()) : ?>
<div class="alert" role="status"><div class="wrap"><b><?php echo esc_html(get_the_title($alert)); ?></b> <a href="<?php echo esc_url(get_permalink($alert)); ?>">Read the update</a></div></div>
<?php endif; ?>
<header class="top">
<?php if ($utility = ripple_site('utility', [])) : ?>
  <div class="utility"><div class="wrap"><span><?php echo esc_html(ripple_site('utility_note')); ?></span><ul><?php ripple_links($utility); ?></ul></div></div>
<?php endif; ?>
  <div class="wrap bar">
    <a class="logo" href="<?php echo esc_url(home_url('/')); ?>"><img src="<?php echo ripple_art('icon.svg'); ?>" alt="" width="44" height="44"><span><?php echo esc_html(ripple_site('logo_text') ?: get_bloginfo('name')); ?></span></a>
    <button class="menu" type="button" aria-expanded="false" aria-controls="nav">Menu</button>
    <nav id="nav" aria-label="Main"><ul><?php ripple_links(ripple_site('menu', [])); ?></ul></nav>
<?php if ($cta = ripple_site('cta', [])) : ?>
    <a class="btn small" href="<?php echo ripple_link($cta[1]); ?>"<?php if (ripple_site('products')) echo ' data-basket'; ?>><?php echo esc_html($cta[0]); ?></a>
<?php endif; ?>
  </div>
</header>
<main id="main">
